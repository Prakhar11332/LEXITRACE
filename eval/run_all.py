"""Run real evaluations for all 6 LexiTrace modules and save results to eval/results/.

Usage:
    python eval/run_all.py

Never tunes on test data and never invents numbers.
"""

from __future__ import annotations

import ast
import csv
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys
import time

# Ensure repo root is importable when invoked as `python eval/run_all.py`.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sklearn.metrics import classification_report, f1_score, precision_score, recall_score

from lexitrace.module1.extract import extract_pdf
from lexitrace.module1.segment import Clause, segment_text
from lexitrace.module3.contradict import check_nli_batch, detect_contradictions
from lexitrace.module4.compare import compare_texts
from lexitrace.module5.obligations import classify_sentence_modality, extract_entities
from lexitrace.module6.qa import HybridRetriever, answer_question

RESULTS_DIR = REPO_ROOT / "eval" / "results"
DATA_DIR = REPO_ROOT / "data"


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _cer(ref: str, hyp: str) -> float:
    """Compute bounded Character Error Rate proxy using 1 - SequenceMatcher ratio on normalized text."""
    r = _norm_ws(ref)[:15000]
    h = _norm_ws(hyp)[:15000]
    if not r:
        return 0.0
    sim = SequenceMatcher(None, r, h).ratio()
    return round(1.0 - sim, 4)


def _save_json(name: str, payload: dict) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / name
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"  Saved {out}")


def eval_m1(max_docs: int = 15) -> dict:
    """M1: Measure PDF extraction error vs official CUAD full_contract_txt ground truth."""
    print("\n[M1] Evaluating PDF extraction error vs CUAD TXT...")
    txt_root = DATA_DIR / "cuad" / "full_contract_txt"
    pdf_root = DATA_DIR / "cuad" / "full_contract_pdf"
    if not txt_root.exists() or not pdf_root.exists():
        return {"status": "missing_data", "error": "CUAD TXT/PDF folders not found in data/cuad/."}

    pdf_by_stem: dict[str, Path] = {}
    for p in pdf_root.rglob("*"):
        if p.suffix.lower() == ".pdf":
            pdf_by_stem[p.stem.lower()] = p

    paired: list[tuple[Path, Path]] = []
    for txt_path in sorted(txt_root.rglob("*.txt")):
        match = pdf_by_stem.get(txt_path.stem.lower())
        if match is not None:
            paired.append((txt_path, match))
        if len(paired) >= max_docs:
            break

    per_doc = []
    cers = []
    token_recalls = []
    for txt_path, pdf_path in paired:
        ref = txt_path.read_text(encoding="utf-8", errors="ignore")
        blocks = extract_pdf(pdf_path)
        hyp = "\n".join(b.text for b in blocks)
        cer = _cer(ref, hyp)
        ref_toks = set(re.findall(r"[a-z0-9]+", ref.lower()))
        hyp_toks = set(re.findall(r"[a-z0-9]+", hyp.lower()))
        tok_rec = len(ref_toks & hyp_toks) / max(1, len(ref_toks))
        cers.append(cer)
        token_recalls.append(tok_rec)
        per_doc.append(
            {
                "document": txt_path.name,
                "pages": max((b.page for b in blocks), default=0),
                "char_error_rate": cer,
                "token_recall": round(tok_rec, 4),
            }
        )

    result = {
        "module": "M1 - Legal Document Processing",
        "dataset": "CUAD v1 (PDF vs TXT)",
        "docs_evaluated": len(per_doc),
        "avg_char_error_rate": round(sum(cers) / max(1, len(cers)), 4),
        "avg_char_similarity": round(1.0 - (sum(cers) / max(1, len(cers))), 4),
        "avg_token_recall": round(sum(token_recalls) / max(1, len(token_recalls)), 4),
        "note": "CER proxy = 1 - SequenceMatcher ratio on normalized first 15,000 chars per contract.",
        "samples": per_doc,
    }
    _save_json("m1_extraction.json", result)
    print(
        f"  docs={result['docs_evaluated']} avg_CER={result['avg_char_error_rate']} "
        f"avg_token_recall={result['avg_token_recall']}"
    )
    return result


def eval_m2() -> dict:
    """M2: Report held-out per-class precision/recall/F1 from contract-level split."""
    print("\n[M2] Loading held-out contract-level split metrics...")
    meta_path = REPO_ROOT / "models" / "risk_model_meta.json"
    if not meta_path.exists():
        return {"status": "missing_model", "error": "models/risk_model_meta.json not found."}

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    result = {
        "module": "M2 - Risk Clause Detection",
        "dataset": "CUAD v1 (contract-level GroupShuffleSplit)",
        **meta,
    }
    _save_json("m2_risk_detection.json", result)
    print(
        f"  overlap={meta['contract_overlap']} accuracy={meta['accuracy']} "
        f"macro_f1={meta['macro_f1']} weighted_f1={meta['weighted_f1']}"
    )
    return result


def eval_m3(max_nli_pairs: int = 240) -> dict:
    """M3: Evaluate DeBERTa-v3 NLI on ContractNLI test split + planted contradiction suite."""
    print("\n[M3] Evaluating DeBERTa-v3 NLI on ContractNLI test split + planted contradictions...")
    test_path = DATA_DIR / "contractnli" / "test.json"
    if not test_path.exists():
        return {"status": "missing_data", "error": "data/contractnli/test.json not found."}

    raw = json.loads(test_path.read_text(encoding="utf-8"))
    hyp_map = {k: v["hypothesis"] for k, v in raw["labels"].items()}

    # Build balanced test subset preserving actual test distribution of annotated spans.
    by_choice: dict[str, list[tuple[str, str, str]]] = {
        "entailment": [],
        "contradiction": [],
        "notmentioned": [],
    }
    for doc in raw["documents"]:
        text = doc["text"]
        spans = doc["spans"]
        anns = doc["annotation_sets"][0]["annotations"]
        for lid, ann in anns.items():
            choice = ann["choice"].lower()
            if choice not in by_choice:
                continue
            hyp = hyp_map[lid]
            if ann["spans"]:
                premise = " ".join(text[spans[s][0] : spans[s][1]] for s in ann["spans"][:3])
            else:
                premise = text[:900]
            by_choice[choice].append((premise[:1000], hyp, choice))

    per_class_cap = max_nli_pairs // 3
    eval_rows = (
        by_choice["contradiction"][:per_class_cap]
        + by_choice["entailment"][:per_class_cap]
        + by_choice["notmentioned"][:per_class_cap]
    )
    pairs = [(r[0], r[1]) for r in eval_rows]
    y_true = [r[2] for r in eval_rows]

    preds_raw = check_nli_batch(pairs, batch_size=16)
    y_pred = []
    for res in preds_raw:
        lbl = str(res["label"]).lower()
        if "contra" in lbl:
            y_pred.append("contradiction")
        elif "entail" in lbl:
            y_pred.append("entailment")
        else:
            y_pred.append("notmentioned")

    labels = ["contradiction", "entailment", "notmentioned"]
    report = classification_report(
        y_true, y_pred, labels=labels, digits=4, output_dict=True, zero_division=0
    )

    # Binary Contradiction vs Non-Contradiction metrics (directly reflects contradiction alert quality).
    yb_true = [1 if y == "contradiction" else 0 for y in y_true]
    yb_pred = [1 if y == "contradiction" else 0 for y in y_pred]
    contra_p = round(float(precision_score(yb_true, yb_pred, zero_division=0)), 4)
    contra_r = round(float(recall_score(yb_true, yb_pred, zero_division=0)), 4)
    contra_f1 = round(float(f1_score(yb_true, yb_pred, zero_division=0)), 4)

    # Planted-contradiction synthetic test contracts (4 planted conflicts, 1 clean control).
    planted_cases = [
        (
            "notice_period_conflict",
            "1. Termination\nEither party may terminate this Agreement upon thirty (30) days prior written notice.\n\n"
            "2. Cancellation Notice\nEither party may terminate this Agreement upon sixty (60) days prior written notice.",
            True,
        ),
        (
            "liability_cap_conflict",
            "1. Liability Cap\nProvider aggregate liability shall not exceed $50,000 under this Agreement.\n\n"
            "2. Uncapped Damages\nProvider shall have unlimited liability and uncapped liability for all claims.",
            True,
        ),
        (
            "governing_law_conflict",
            "1. Governing Law\nThis Agreement shall be governed by the laws of California.\n\n"
            "2. Venue and Law\nThis Agreement shall be governed by the laws of New York.",
            True,
        ),
        (
            "assignment_conflict",
            "1. Assignment\nCustomer shall not assign this Agreement to any third party.\n\n"
            "2. Transfer Rights\nCustomer may freely assign this Agreement without consent to any affiliate.",
            True,
        ),
        (
            "clean_control",
            "1. Definitions\nConfidential Information means non-public technical data.\n\n"
            "2. Governing Law\nThis Agreement shall be governed by the laws of Delaware.",
            False,
        ),
    ]
    planted_results = []
    planted_correct = 0
    for name, text, should_flag in planted_cases:
        findings = detect_contradictions(segment_text(text), use_nli=True)
        flagged = len(findings) > 0
        ok = flagged == should_flag
        planted_correct += int(ok)
        planted_results.append(
            {
                "case": name,
                "expected_contradiction": should_flag,
                "detected_contradiction": flagged,
                "count": len(findings),
                "correct": ok,
                "top_explanation": findings[0].explanation if findings else "",
            }
        )

    result = {
        "module": "M3 - Cross-Clause Contradiction Detection",
        "dataset": "ContractNLI test split (balanced subset, zero-shot DeBERTa-v3-small) + 5 planted cases",
        "model": "cross-encoder/nli-deberta-v3-small",
        "pairs_evaluated": len(eval_rows),
        "available_test_counts": {k: len(v) for k, v in by_choice.items()},
        "three_class_accuracy": round(float(report["accuracy"]), 4),
        "three_class_macro_f1": round(float(report["macro avg"]["f1-score"]), 4),
        "contradiction_binary": {
            "precision": contra_p,
            "recall": contra_r,
            "f1": contra_f1,
        },
        "per_class": {
            lbl: {
                "precision": round(float(report[lbl]["precision"]), 4),
                "recall": round(float(report[lbl]["recall"]), 4),
                "f1": round(float(report[lbl]["f1-score"]), 4),
                "support": int(report[lbl]["support"]),
            }
            for lbl in labels
        },
        "planted_contradictions": {
            "passed": planted_correct,
            "total": len(planted_cases),
            "accuracy": round(planted_correct / len(planted_cases), 4),
            "cases": planted_results,
        },
    }
    _save_json("m3_contradiction.json", result)
    print(
        f"  3-class acc={result['three_class_accuracy']} macro_f1={result['three_class_macro_f1']} "
        f"| contra P={contra_p} R={contra_r} F1={contra_f1} "
        f"| planted={planted_correct}/{len(planted_cases)}"
    )
    return result


def eval_m4() -> dict:
    """M4: Precision and recall on known edits across real CUAD version pairs."""
    print("\n[M4] Evaluating contract version comparison on CUAD version pairs...")
    key_path = DATA_DIR / "version_pairs" / "answer_key.json"
    if not key_path.exists():
        return {"status": "missing_data", "error": "data/version_pairs/answer_key.json not found."}

    pairs = json.loads(key_path.read_text(encoding="utf-8"))
    tp = fp = fn = 0
    material_tp = material_fn = 0

    for entry in pairs:
        v1 = Path(entry["v1_path"]).read_text(encoding="utf-8")
        v2 = Path(entry["v2_path"]).read_text(encoding="utf-8")
        comp = compare_texts(v1, v2, "v1", "v2")
        changed_diffs = [d for d in comp.diffs if d.status != "unchanged"]

        matched_diff_idxs: set[int] = set()
        for edit in entry["edits"]:
            needle = (edit.get("new") or edit.get("old") or "").strip().lower()[:60]
            etype = edit["type"]
            found_idx = -1
            for di, diff in enumerate(changed_diffs):
                hay = f"{diff.clause_id} {diff.heading} {diff.v1_text} {diff.v2_text}".lower()
                status_ok = diff.status == etype or (etype in ("deleted", "added") and diff.status == "modified")
                # Match either the start of the edit or key tokens from the edited clause.
                if status_ok and needle and (needle[:25] in hay or needle[-25:] in hay):
                    found_idx = di
                    break
            if found_idx != -1:
                tp += 1
                matched_diff_idxs.add(found_idx)
                if edit.get("material"):
                    if changed_diffs[found_idx].material:
                        material_tp += 1
                    else:
                        material_fn += 1
            else:
                fn += 1
                if edit.get("material"):
                    material_fn += 1

        fp += max(0, len(changed_diffs) - len(matched_diff_idxs))

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = 2 * precision * recall / max(1e-9, precision + recall)
    mat_recall = material_tp / max(1, material_tp + material_fn)

    result = {
        "module": "M4 - Contract Version Intelligence",
        "dataset": "CUAD-derived version pairs with answer key",
        "pairs_evaluated": len(pairs),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "material_change_recall": round(mat_recall, 4),
    }
    _save_json("m4_version_compare.json", result)
    print(
        f"  pairs={len(pairs)} P={result['precision']} R={result['recall']} "
        f"F1={result['f1']} material_recall={result['material_change_recall']}"
    )
    return result


def eval_m5() -> dict:
    """M5: Evaluate obligation/deontic F1 on LexDeMod + date accuracy on CUAD."""
    print("\n[M5] Evaluating obligations on LexDeMod and date accuracy on CUAD...")
    csv_path = DATA_DIR / "lexdemod" / "deontic_data" / "test_annotated_data.csv"
    cuad_path = DATA_DIR / "cuad" / "CUAD_v1.json"

    lex_metrics: dict = {}
    if csv_path.exists():
        y_true_obl, y_pred_obl = [], []
        seen_sents: dict[str, set[str]] = {}
        with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            for row in reader:
                text = re.sub(r"^\[[^\]]+\]\s*", "", row["text"]).strip()
                if not text:
                    continue
                span_dict = ast.literal_eval(row["span"]) if row.get("span") else {}
                lbls = seen_sents.setdefault(text, set())
                for k in span_dict:
                    lbls.add(k)

        for sent, lbls in seen_sents.items():
            # Binary obligation/prohibition/entitlement detection (any deontic modality).
            has_deontic = int(bool(lbls & {"obl", "pro", "ent"}))
            pred_mod = classify_sentence_modality(sent)
            pred_deontic = int(pred_mod in {"obligation", "prohibition", "entitlement"})
            y_true_obl.append(has_deontic)
            y_pred_obl.append(pred_deontic)

        # Also evaluate strict obligation+prohibition recall/precision.
        y_true_op, y_pred_op = [], []
        for sent, lbls in seen_sents.items():
            gt = int(bool(lbls & {"obl", "pro"}))
            pm = classify_sentence_modality(sent)
            pr = int(pm in {"obligation", "prohibition"})
            y_true_op.append(gt)
            y_pred_op.append(pr)

        lex_metrics = {
            "unique_sentences": len(seen_sents),
            "deontic_precision": round(float(precision_score(y_true_obl, y_pred_obl, zero_division=0)), 4),
            "deontic_recall": round(float(recall_score(y_true_obl, y_pred_obl, zero_division=0)), 4),
            "deontic_f1": round(float(f1_score(y_true_obl, y_pred_obl, zero_division=0)), 4),
            "obligation_prohibition_precision": round(float(precision_score(y_true_op, y_pred_op, zero_division=0)), 4),
            "obligation_prohibition_recall": round(float(recall_score(y_true_op, y_pred_op, zero_division=0)), 4),
            "obligation_prohibition_f1": round(float(f1_score(y_true_op, y_pred_op, zero_division=0)), 4),
        }

    # Date extraction accuracy on CUAD contracts with annotated Effective/Agreement Date.
    date_hits = date_total = 0
    if cuad_path.exists():
        contracts = json.loads(cuad_path.read_text(encoding="utf-8"))["data"]
        for c in contracts[:80]:
            para = c["paragraphs"][0]
            ctx = para["context"]
            gt_dates = []
            for qa in para["qas"]:
                cat = qa["id"].split("__")[-1].strip().lower()
                if cat in ("effective date", "agreement date", "expiration date"):
                    for ans in qa["answers"]:
                        gt_dates.append(ans["text"])
            if not gt_dates:
                continue
            # Check if extracted dates from the clause/snippet match a ground-truth date year/month.
            pred_dates = extract_entities([Clause(id="c1", heading="", text=ctx[:12000], page=1, clean_text="")]).dates
            pred_low = " | ".join(pred_dates).lower()
            matched = False
            for gd in gt_dates:
                year_m = re.search(r"\b(19|20)\d{2}\b", gd)
                month_m = re.search(
                    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
                    gd,
                    re.IGNORECASE,
                )
                if year_m and year_m.group(0) in pred_low:
                    if not month_m or month_m.group(0).lower() in pred_low:
                        matched = True
                        break
            date_total += 1
            if matched:
                date_hits += 1

    result = {
        "module": "M5 - Obligation & Deadline Extraction",
        "lexdemod": lex_metrics,
        "cuad_date_extraction": {
            "contracts_evaluated": date_total,
            "matched": date_hits,
            "accuracy": round(date_hits / max(1, date_total), 4),
        },
    }
    _save_json("m5_obligations.json", result)
    print(
        f"  LexDeMod obl/pro F1={lex_metrics.get('obligation_prohibition_f1')} "
        f"| deontic F1={lex_metrics.get('deontic_f1')} "
        f"| CUAD date acc={result['cuad_date_extraction']['accuracy']} ({date_hits}/{date_total})"
    )
    return result


def eval_m6(max_queries_per_bench: int = 60) -> dict:
    """M6: Evaluate recall@k and precision@k on LegalBench-RAG + unanswerable abstention."""
    print("\n[M6] Evaluating Hybrid BM25 + SBERT RAG on LegalBench-RAG...")
    bench_dir = DATA_DIR / "legalbenchrag" / "benchmarks"
    corpus_dir = DATA_DIR / "legalbenchrag" / "corpus"
    if not bench_dir.exists() or not corpus_dir.exists():
        return {"status": "missing_data", "error": "data/legalbenchrag/ not found."}

    bench_results = {}
    overall_r = {1: [], 3: [], 5: []}
    overall_p = {1: [], 3: [], 5: []}

    for bench_name in ("cuad.json", "contractnli.json"):
        bp = bench_dir / bench_name
        if not bp.exists():
            continue
        tests = json.loads(bp.read_text(encoding="utf-8"))["tests"]
        # Pick queries whose corpus file exists, caching HybridRetriever per document.
        by_file: dict[str, list[dict]] = {}
        for t in tests:
            if not t.get("snippets"):
                continue
            fp = t["snippets"][0]["file_path"]
            if (corpus_dir / fp).exists():
                by_file.setdefault(fp, []).append(t)

        r_scores = {1: [], 3: [], 5: []}
        p_scores = {1: [], 3: [], 5: []}
        evaluated = 0

        for fp, doc_tests in sorted(by_file.items()):
            if evaluated >= max_queries_per_bench:
                break
            raw_text = (corpus_dir / fp).read_text(encoding="utf-8", errors="ignore")
            clauses = segment_text(raw_text)
            if len(clauses) < 2:
                continue
            retriever = HybridRetriever(clauses)

            for t in doc_tests[:5]:
                if evaluated >= max_queries_per_bench:
                    break
                query = t["query"]
                gt_answers = [_norm_ws(sn["answer"])[:100] for sn in t["snippets"] if sn.get("answer")]
                if not gt_answers:
                    continue

                hits = retriever.search(query, top_k=5, depth="Deep")
                hit_flags = []
                for h in hits:
                    h_norm = _norm_ws(h.full_text)
                    is_rel = any(
                        (ans[:40] in h_norm) or (SequenceMatcher(None, ans[:80], h_norm[:max(80, len(ans))]).ratio() >= 0.45)
                        for ans in gt_answers
                    )
                    hit_flags.append(is_rel)

                for k in (1, 3, 5):
                    top_flags = hit_flags[:k]
                    rel_found = sum(top_flags)
                    r_scores[k].append(1.0 if rel_found > 0 else 0.0)
                    p_scores[k].append(rel_found / max(1, len(top_flags)))
                    overall_r[k].append(1.0 if rel_found > 0 else 0.0)
                    overall_p[k].append(rel_found / max(1, len(top_flags)))
                evaluated += 1

        bench_results[bench_name.replace(".json", "")] = {
            "queries_evaluated": evaluated,
            "recall_at_1": round(sum(r_scores[1]) / max(1, len(r_scores[1])), 4),
            "recall_at_3": round(sum(r_scores[3]) / max(1, len(r_scores[3])), 4),
            "recall_at_5": round(sum(r_scores[5]) / max(1, len(r_scores[5])), 4),
            "precision_at_1": round(sum(p_scores[1]) / max(1, len(p_scores[1])), 4),
            "precision_at_3": round(sum(p_scores[3]) / max(1, len(p_scores[3])), 4),
            "precision_at_5": round(sum(p_scores[5]) / max(1, len(p_scores[5])), 4),
        }

    # Unanswerable questions abstention test on samples/nda.docx.
    from lexitrace.module1.pipeline import process_document

    nda_clauses = process_document(REPO_ROOT / "samples" / "nda.docx")
    nda_retriever = HybridRetriever(nda_clauses)
    unanswerable = [
        "What is the company's employee dental insurance copay?",
        "Who is the captain of the cricket team in this agreement?",
        "What is the flight departure gate and baggage allowance?",
        "How many sick leave days are granted per calendar year?",
        "What is the monthly residential rent and pet deposit fee?",
    ]
    abstained = 0
    unans_details = []
    for q in unanswerable:
        resp = answer_question(q, nda_clauses, mode="Exact quotes", depth="Quick", retriever=nda_retriever)
        ok = not resp.answered and resp.answer == "Not found"
        abstained += int(ok)
        unans_details.append({"question": q, "answer": resp.answer, "abstained": ok, "confidence": resp.confidence})

    result = {
        "module": "M6 - Evidence-Linked Hybrid RAG QA",
        "dataset": "LegalBench-RAG (cuad + contractnli) + 5 unanswerable questions",
        "overall": {
            "queries_evaluated": len(overall_r[1]),
            "recall_at_1": round(sum(overall_r[1]) / max(1, len(overall_r[1])), 4),
            "recall_at_3": round(sum(overall_r[3]) / max(1, len(overall_r[3])), 4),
            "recall_at_5": round(sum(overall_r[5]) / max(1, len(overall_r[5])), 4),
            "precision_at_1": round(sum(overall_p[1]) / max(1, len(overall_p[1])), 4),
            "precision_at_3": round(sum(overall_p[3]) / max(1, len(overall_p[3])), 4),
            "precision_at_5": round(sum(overall_p[5]) / max(1, len(overall_p[5])), 4),
        },
        "by_benchmark": bench_results,
        "unanswerable": {
            "abstained": abstained,
            "total": len(unanswerable),
            "abstention_rate": round(abstained / len(unanswerable), 4),
            "questions": unans_details,
        },
    }
    _save_json("m6_rag.json", result)
    print(
        f"  overall R@1={result['overall']['recall_at_1']} R@3={result['overall']['recall_at_3']} "
        f"R@5={result['overall']['recall_at_5']} | P@1={result['overall']['precision_at_1']} "
        f"| unanswerable={abstained}/{len(unanswerable)}"
    )
    return result


def main() -> None:
    t0 = time.time()
    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modules": {
            "m1": eval_m1(),
            "m2": eval_m2(),
            "m3": eval_m3(),
            "m4": eval_m4(),
            "m5": eval_m5(),
            "m6": eval_m6(),
        },
    }
    summary["runtime_seconds"] = round(time.time() - t0, 1)
    _save_json("summary.json", summary)
    print(f"\nAll evaluations finished in {summary['runtime_seconds']}s -> eval/results/summary.json")


if __name__ == "__main__":
    main()
