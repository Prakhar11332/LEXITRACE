"""Train a calibrated word+char TF-IDF + LinearSVC risk classifier on CUAD.

Uses a contract-level GroupShuffleSplit so NO contract appears in both
train and test splits (prevents data leakage across clauses from the same file).
"""

from __future__ import annotations

import json
from pathlib import Path
import random

from huggingface_hub import hf_hub_download
import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from lexitrace.module1.segment import Clause, segment_text

# Map lowercase CUAD question categories to LexiTrace target risk classes.
CUAD_TO_TARGET = {
    "termination for convenience": "Termination",
    "notice period to terminate renewal": "Termination",
    "renewal term": "Termination",
    "post-termination services": "Termination",
    "cap on liability": "Liability",
    "uncapped liability": "Liability",
    "liquidated damages": "Liability",
    "non-compete": "Restrictive",
    "exclusivity": "Restrictive",
    "no-solicit of customers": "Restrictive",
    "no-solicit of employees": "Restrictive",
    "non-disparagement": "Restrictive",
    "most favored nation": "Restrictive",
    "anti-assignment": "Assignment",
    "change of control": "Assignment",
    "ip ownership assignment": "IP_License",
    "license grant": "IP_License",
    "revenue/profit sharing": "Payment",
    "minimum commitment": "Payment",
    "price restrictions": "Payment",
}

LOCAL_CUAD_JSON = Path("data/cuad/CUAD_v1.json")
DEFAULT_MODEL_PATH = Path("models/risk_model.joblib")
DEFAULT_META_PATH = Path("models/risk_model_meta.json")
RANDOM_SEED = 42
OTHER_MULTIPLIER = 3  # Keep more diverse 'Other' clauses while class_weight balances training.


def load_cuad_json() -> list[dict]:
    """Load CUAD_v1.json from data/cuad/ or fall back to Hugging Face cache."""
    if LOCAL_CUAD_JSON.exists():
        with open(LOCAL_CUAD_JSON, "r", encoding="utf-8") as f:
            return json.load(f)["data"]

    json_path = hf_hub_download(
        repo_id="theatticusproject/cuad",
        filename="CUAD_v1/CUAD_v1.json",
        repo_type="dataset",
    )
    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)["data"]


def _extract_target_spans(qas: list[dict]) -> list[tuple[int, int, str]]:
    """Collect (start, end, target_label) spans for mapped CUAD categories."""
    spans: list[tuple[int, int, str]] = []
    for qa in qas:
        category = qa["id"].split("__")[-1].strip().lower()
        target_label = CUAD_TO_TARGET.get(category)
        if not target_label:
            continue

        for answer in qa.get("answers", []):
            start = int(answer["answer_start"])
            end = start + len(answer["text"])
            spans.append((start, end, target_label))
    return spans


def _find_clause_span(context: str, clause: Clause, search_from: int) -> tuple[int, int]:
    """Locate the [start, end) character span of a segmented clause in context."""
    lines = [ln.strip() for ln in clause.text.splitlines() if ln.strip()]
    if not lines:
        return -1, -1

    start_idx = context.find(lines[0], search_from)
    if start_idx == -1:
        start_idx = context.find(lines[0][:30], search_from)
    if start_idx == -1:
        return -1, -1

    end_idx = context.find(lines[-1], start_idx)
    if end_idx != -1:
        return start_idx, end_idx + len(lines[-1])
    return start_idx, start_idx + len(clause.text)


def _label_clause_by_overlap(
    clause_start: int,
    clause_end: int,
    target_spans: list[tuple[int, int, str]],
) -> str:
    """Assign the target label with significant character overlap, or 'Other'."""
    clause_len = max(1, clause_end - clause_start)
    best_label = "Other"
    best_overlap = 0

    for span_start, span_end, label in target_spans:
        overlap = min(clause_end, span_end) - max(clause_start, span_start)
        if overlap <= 0:
            continue
        span_len = max(1, span_end - span_start)
        min_required = min(25, int(0.2 * min(clause_len, span_len)))
        if overlap >= min_required and overlap > best_overlap:
            best_overlap = overlap
            best_label = label

    return best_label


def build_training_dataset(
    contracts: list[dict],
) -> tuple[list[str], list[str], list[str]]:
    """Segment all CUAD contracts with Module 1 and keep contract IDs for group splitting."""
    samples_by_label: dict[str, list[tuple[str, str]]] = {}
    total_contracts = len(contracts)

    for idx, contract in enumerate(contracts, start=1):
        contract_id = contract["title"]
        paragraph = contract["paragraphs"][0]
        context = paragraph["context"]
        target_spans = _extract_target_spans(paragraph["qas"])

        clauses = segment_text(context)
        cursor = 0
        for clause in clauses:
            text_for_model = clause.clean_text or clause.text
            if not text_for_model.strip():
                continue

            c_start, c_end = _find_clause_span(context, clause, cursor)
            if c_start == -1:
                continue
            cursor = c_end

            label = _label_clause_by_overlap(c_start, c_end, target_spans)
            samples_by_label.setdefault(label, []).append((text_for_model, contract_id))

        if idx % 100 == 0 or idx == total_contracts:
            print(f"Segmented {idx}/{total_contracts} contracts...")

    return _balance_other_class(samples_by_label)


def _balance_other_class(
    samples_by_label: dict[str, list[tuple[str, str]]],
) -> tuple[list[str], list[str], list[str]]:
    """Downsample 'Other' to keep training fast while preserving diverse boilerplate."""
    rng = random.Random(RANDOM_SEED)
    positive_counts = [
        len(items) for label, items in samples_by_label.items() if label != "Other"
    ]
    avg_pos = max(1, sum(positive_counts) // len(positive_counts))
    target_other_count = avg_pos * OTHER_MULTIPLIER

    texts: list[str] = []
    labels: list[str] = []
    groups: list[str] = []

    print("\nClass counts before downsampling 'Other':")
    for label in sorted(samples_by_label):
        print(f"  {label}: {len(samples_by_label[label])}")

    for label, items in sorted(samples_by_label.items()):
        if label == "Other" and len(items) > target_other_count:
            chosen = rng.sample(items, target_other_count)
        else:
            chosen = items
        for text, group in chosen:
            texts.append(text)
            labels.append(label)
            groups.append(group)

    print(f"\nBalanced dataset size: {len(texts)} clauses (Other={target_other_count})")
    return texts, labels, groups


def _build_pipeline() -> Pipeline:
    """Build a word+char TF-IDF feature extractor paired with a calibrated LinearSVC."""
    features = FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=80000,
                    sublinear_tf=True,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=5,
                    max_features=80000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    base_svc = LinearSVC(C=0.6, class_weight="balanced", random_state=RANDOM_SEED)
    calibrated_svc = CalibratedClassifierCV(estimator=base_svc, cv=3, method="sigmoid")
    return Pipeline([("features", features), ("clf", calibrated_svc)])


def train_and_save_model(
    texts: list[str],
    labels: list[str],
    groups: list[str],
    output_path: Path = DEFAULT_MODEL_PATH,
    meta_path: Path = DEFAULT_META_PATH,
) -> tuple[Pipeline, dict]:
    """Train with contract-level GroupShuffleSplit, report honest metrics, and save model."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_SEED)
    train_idx, test_idx = next(splitter.split(texts, labels, groups=groups))

    X_train = [texts[i] for i in train_idx]
    y_train = [labels[i] for i in train_idx]
    X_test = [texts[i] for i in test_idx]
    y_test = [labels[i] for i in test_idx]

    train_contracts = {groups[i] for i in train_idx}
    test_contracts = {groups[i] for i in test_idx}
    overlap = train_contracts & test_contracts

    print(
        f"\nContract-level split: train={len(train_contracts)} contracts ({len(X_train)} clauses), "
        f"test={len(test_contracts)} contracts ({len(X_test)} clauses), "
        f"contract overlap={len(overlap)}"
    )

    pipeline = _build_pipeline()
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)
    class_names = sorted(set(labels))

    report_dict = classification_report(
        y_test, y_pred, labels=class_names, digits=4, output_dict=True, zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=class_names).tolist()

    print("\nClassification Report (20% held-out contracts):")
    print(classification_report(y_test, y_pred, labels=class_names, digits=3, zero_division=0))

    print("Confusion Matrix (rows=true, cols=predicted):")
    print("Labels:", class_names)
    print(confusion_matrix(y_test, y_pred, labels=class_names))

    # Save metadata BEFORE refitting so eval/run_all.py can report exact held-out test metrics.
    meta = {
        "split_method": "GroupShuffleSplit by contract title (80/20, seed=42)",
        "train_contracts": len(train_contracts),
        "test_contracts": len(test_contracts),
        "contract_overlap": len(overlap),
        "train_clauses": len(X_train),
        "test_clauses": len(X_test),
        "total_balanced_clauses": len(texts),
        "classes": class_names,
        "accuracy": round(float(report_dict["accuracy"]), 4),
        "macro_f1": round(float(report_dict["macro avg"]["f1-score"]), 4),
        "weighted_f1": round(float(report_dict["weighted avg"]["f1-score"]), 4),
        "per_class": {
            cls: {
                "precision": round(float(report_dict[cls]["precision"]), 4),
                "recall": round(float(report_dict[cls]["recall"]), 4),
                "f1": round(float(report_dict[cls]["f1-score"]), 4),
                "support": int(report_dict[cls]["support"]),
            }
            for cls in class_names
        },
        "confusion_matrix": cm,
        "rule_based_classes": ["Indemnity", "Confidentiality"],
    }

    # Refit on the full balanced dataset for production inference.
    pipeline.fit(texts, labels)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, output_path)
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"\nSaved trained model to {output_path} and metrics to {meta_path}")
    return pipeline, meta


def main() -> None:
    """Run the end-to-end CUAD loading, group-split training, and saving script."""
    contracts = load_cuad_json()
    texts, labels, groups = build_training_dataset(contracts)
    train_and_save_model(texts, labels, groups)


if __name__ == "__main__":
    main()
