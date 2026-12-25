"""Cross-clause contradiction detection using Sentence-BERT, DeBERTa-v3 NLI, and rules.

Pipeline:
1. Embed clauses with Sentence-BERT (all-MiniLM-L6-v2) and pair semantically related clauses.
2. Run DeBERTa-v3 NLI on each related pair to score contradiction probability.
3. Apply deterministic rules for conflicting notice periods, durations, amounts, dates,
   governing law jurisdictions, and direct obligation negations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re

import numpy as np

from lexitrace.module1.segment import Clause

EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
NLI_MODEL_NAME = "cross-encoder/nli-deberta-v3-small"

_EMBED_MODEL = None
_NLI_MODEL = None

_DURATION_RE = re.compile(
    r"\b(\d{1,4})\s*(?:\(\d{1,4}\)\s*)?(day|days|week|weeks|month|months|year|years)\b",
    re.IGNORECASE,
)
_MONEY_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
_DATE_RE = re.compile(
    r"\b((?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
_STATES_RE = re.compile(
    r"\blaws?\s+of\s+(?:the\s+state\s+of\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
)

_DURATION_TOPIC_KEYWORDS = {
    "notice": ("notice", "terminate", "termination", "cancel", "cancellation"),
    "payment_window": ("pay", "payment", "invoice", "net ", "due", "remit"),
    "survival": ("survive", "survival", "confidential", "following termination"),
    "renewal": ("renew", "renewal", "auto-renew", "automatically renew"),
    "term": ("term of this agreement", "remain in effect", "initial term", "effective for"),
}
_MONEY_TOPIC_KEYWORDS = {
    "liability_cap": ("liability", "exceed", "cap", "aggregate", "maximum", "damages"),
    "fee_amount": ("fee", "payment", "price", "minimum", "commitment", "retainer"),
}


@dataclass
class ContradictionFinding:
    """Represents a potential conflict between two clauses in the same contract."""

    clause_a_id: str
    clause_a_page: int
    clause_a_heading: str
    clause_a_text: str
    clause_b_id: str
    clause_b_page: int
    clause_b_heading: str
    clause_b_text: str
    kind: str  # "nli" | "rule" | "nli+rule"
    conflict_type: str
    severity: str  # "High" | "Medium"
    similarity: float
    contradiction_score: float
    explanation: str

    def to_dict(self) -> dict:
        return asdict(self)


def _get_device() -> str:
    """Pick Apple MPS GPU when available, else CUDA, else CPU."""
    try:
        import torch

        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def get_embed_model():
    """Load and cache Sentence-BERT (all-MiniLM-L6-v2)."""
    global _EMBED_MODEL
    if _EMBED_MODEL is None:
        from sentence_transformers import SentenceTransformer

        _EMBED_MODEL = SentenceTransformer(EMBED_MODEL_NAME, device=_get_device())
    return _EMBED_MODEL


def get_nli_model():
    """Load and cache DeBERTa-v3 NLI sequence classifier."""
    global _NLI_MODEL
    if _NLI_MODEL is None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        device = _get_device()
        tokenizer = AutoTokenizer.from_pretrained(NLI_MODEL_NAME)
        model = AutoModelForSequenceClassification.from_pretrained(NLI_MODEL_NAME)
        model.to(device)
        model.eval()
        _NLI_MODEL = (tokenizer, model, device, torch)
    return _NLI_MODEL


def check_nli_pair(premise: str, hypothesis: str) -> dict[str, float | str]:
    """Run DeBERTa-v3 NLI on (premise, hypothesis) and return label + probabilities."""
    tokenizer, model, device, torch = get_nli_model()
    inputs = tokenizer(
        premise,
        hypothesis,
        return_tensors="pt",
        truncation=True,
        max_length=512,
    ).to(device)
    with torch.no_grad():
        logits = model(**inputs).logits[0]
        probs = torch.softmax(logits, dim=-1).cpu().numpy()

    id2label = {int(k): v.lower() for k, v in model.config.id2label.items()}
    scores: dict[str, float] = {}
    for idx, prob in enumerate(probs):
        lbl = id2label.get(idx, str(idx))
        if "contra" in lbl:
            scores["contradiction"] = float(prob)
        elif "entail" in lbl:
            scores["entailment"] = float(prob)
        else:
            scores["neutral"] = float(prob)

    for k in ("contradiction", "entailment", "neutral"):
        scores.setdefault(k, 0.0)

    best_label = max(scores, key=lambda k: scores[k])
    return {"label": best_label, **scores}


def check_nli_batch(pairs: list[tuple[str, str]], batch_size: int = 16) -> list[dict[str, float | str]]:
    """Run DeBERTa-v3 NLI in batches for fast evaluation and document analysis."""
    if not pairs:
        return []
    tokenizer, model, device, torch = get_nli_model()
    id2label = {int(k): v.lower() for k, v in model.config.id2label.items()}
    results: list[dict[str, float | str]] = []

    for start in range(0, len(pairs), batch_size):
        batch = pairs[start : start + batch_size]
        premises = [p for p, _ in batch]
        hypotheses = [h for _, h in batch]
        inputs = tokenizer(
            premises,
            hypotheses,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=512,
        ).to(device)
        with torch.no_grad():
            logits = model(**inputs).logits
            probs_batch = torch.softmax(logits, dim=-1).cpu().numpy()

        for probs in probs_batch:
            scores = {"contradiction": 0.0, "entailment": 0.0, "neutral": 0.0}
            for idx, prob in enumerate(probs):
                lbl = id2label.get(idx, str(idx))
                if "contra" in lbl:
                    scores["contradiction"] = float(prob)
                elif "entail" in lbl:
                    scores["entailment"] = float(prob)
                else:
                    scores["neutral"] = float(prob)
            best_label = max(scores, key=lambda k: scores[k])
            results.append({"label": best_label, **scores})

    return results


def _to_days(value: int, unit: str) -> int:
    u = unit.lower()
    if u.startswith("week"):
        return value * 7
    if u.startswith("month"):
        return value * 30
    if u.startswith("year"):
        return value * 365
    return value


def _extract_durations(text: str) -> list[tuple[int, str]]:
    out = []
    for m in _DURATION_RE.finditer(text):
        val = int(m.group(1))
        unit = m.group(2)
        out.append((_to_days(val, unit), m.group(0)))
    return out


def _extract_amounts(text: str) -> list[tuple[float, str]]:
    out = []
    for m in _MONEY_RE.finditer(text):
        try:
            num = float(m.group(1).replace(",", ""))
            out.append((num, m.group(0)))
        except ValueError:
            pass
    return out


def _extract_dates(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", m.group(1)).lower() for m in _DATE_RE.finditer(text)]


def _extract_governing_states(text: str) -> list[str]:
    if "govern" not in text.lower() and "laws of" not in text.lower():
        return []
    return [m.group(1).strip().title() for m in _STATES_RE.finditer(text)]


def _check_rule_conflict(c1: Clause, c2: Clause) -> tuple[str, str, str] | None:
    """Detect deterministic conflicts between two clauses.

    Returns (conflict_type, severity, explanation) or None.
    """
    t1_low = f"{c1.heading} {c1.text}".lower()
    t2_low = f"{c2.heading} {c2.text}".lower()

    # 1. Conflicting governing law jurisdictions.
    s1 = _extract_governing_states(c1.text)
    s2 = _extract_governing_states(c2.text)
    if s1 and s2 and set(s1) != set(s2):
        return (
            "conflicting_governing_law",
            "High",
            f"Clauses specify different governing jurisdictions: {s1[0]} vs {s2[0]}.",
        )

    # 2. Conflicting notice periods / durations on the same topic.
    d1 = _extract_durations(c1.text)
    d2 = _extract_durations(c2.text)
    if d1 and d2:
        for topic, kws in _DURATION_TOPIC_KEYWORDS.items():
            if any(k in t1_low for k in kws) and any(k in t2_low for k in kws):
                days1 = {d[0] for d in d1}
                days2 = {d[0] for d in d2}
                if days1.isdisjoint(days2):
                    return (
                        f"conflicting_{topic}_duration",
                        "High",
                        f"Clauses state different {topic.replace('_', ' ')} durations: "
                        f"'{d1[0][1]}' vs '{d2[0][1]}'.",
                    )

    # 3. Conflicting monetary amounts on liability cap or fee commitment.
    a1 = _extract_amounts(c1.text)
    a2 = _extract_amounts(c2.text)
    if a1 and a2:
        for topic, kws in _MONEY_TOPIC_KEYWORDS.items():
            if any(k in t1_low for k in kws) and any(k in t2_low for k in kws):
                vals1 = {a[0] for a in a1}
                vals2 = {a[0] for a in a2}
                if vals1.isdisjoint(vals2):
                    return (
                        f"conflicting_{topic}_amount",
                        "High",
                        f"Clauses specify different {topic.replace('_', ' ')} amounts: "
                        f"'{a1[0][1]}' vs '{a2[0][1]}'.",
                    )

    # 4. Capped vs uncapped liability clash.
    cap1 = any(k in t1_low for k in ("shall not exceed", "capped at", "aggregate liability"))
    cap2 = any(k in t2_low for k in ("shall not exceed", "capped at", "aggregate liability"))
    uncap1 = any(k in t1_low for k in ("uncapped", "unlimited liability", "without limit"))
    uncap2 = any(k in t2_low for k in ("uncapped", "unlimited liability", "without limit"))
    if (cap1 and uncap2) or (cap2 and uncap1):
        return (
            "liability_cap_conflict",
            "High",
            "One clause caps liability while the other states unlimited/uncapped liability.",
        )

    # 5. Conflicting effective / termination / expiration dates.
    dt1 = _extract_dates(c1.text)
    dt2 = _extract_dates(c2.text)
    if dt1 and dt2 and set(dt1).isdisjoint(set(dt2)):
        for kw in ("effective date", "expire", "expiration", "terminate", "termination", "commence"):
            if kw in t1_low and kw in t2_low:
                return (
                    "conflicting_date",
                    "High",
                    f"Clauses reference different dates for '{kw}': '{dt1[0]}' vs '{dt2[0]}'.",
                )

    # 6. Direct assignment permission vs prohibition conflict.
    if "assign" in t1_low and "assign" in t2_low:
        forbid1 = "may not assign" in t1_low or "shall not assign" in t1_low
        forbid2 = "may not assign" in t2_low or "shall not assign" in t2_low
        allow1 = "freely assign" in t1_low or "may assign without" in t1_low
        allow2 = "freely assign" in t2_low or "may assign without" in t2_low
        if (forbid1 and allow2) or (forbid2 and allow1):
            return (
                "conflicting_assignment",
                "High",
                "One clause prohibits assignment while the other permits free assignment without consent.",
            )

    # 7. Termination allowed vs prohibited conflict.
    if "terminat" in t1_low and "terminat" in t2_low:
        conv1 = "for convenience" in t1_low or "without cause" in t1_low or "at any time" in t1_low
        conv2 = "for convenience" in t2_low or "without cause" in t2_low or "at any time" in t2_low
        noconv1 = "may not terminate" in t1_low or "non-cancellable" in t1_low or "cannot terminate" in t1_low
        noconv2 = "may not terminate" in t2_low or "non-cancellable" in t2_low or "cannot terminate" in t2_low
        if (conv1 and noconv2) or (conv2 and noconv1):
            return (
                "conflicting_termination_right",
                "High",
                "One clause permits early/convenience termination while the other prohibits termination.",
            )

    return None


def detect_contradictions(
    clauses: list[Clause],
    sim_threshold: float = 0.45,
    nli_threshold: float = 0.65,
    max_pairs: int = 40,
    use_nli: bool = True,
) -> list[ContradictionFinding]:
    """Find potential contradictions across clauses using SBERT + DeBERTa NLI + rules."""
    if len(clauses) < 2:
        return []

    # Skip very tiny header-only fragments to avoid noise.
    eligible = [c for c in clauses if len(c.text.split()) >= 5]
    if len(eligible) < 2:
        return []

    embed_model = get_embed_model()
    texts = [f"{c.heading}. {c.text}" if c.heading else c.text for c in eligible]
    embeddings = embed_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    sim_matrix = np.matmul(embeddings, embeddings.T)

    candidate_pairs: list[tuple[int, int, float]] = []
    rule_hits: dict[tuple[int, int], tuple[str, str, str]] = {}

    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            sim = float(sim_matrix[i, j])
            rule_res = _check_rule_conflict(eligible[i], eligible[j])
            if rule_res is not None:
                rule_hits[(i, j)] = rule_res
                candidate_pairs.append((i, j, sim))
            elif sim >= sim_threshold:
                candidate_pairs.append((i, j, sim))

    # Keep rule hits first, then highest-similarity semantic pairs.
    candidate_pairs.sort(key=lambda item: (0 if (item[0], item[1]) in rule_hits else 1, -item[2]))
    candidate_pairs = candidate_pairs[:max_pairs]

    nli_results: list[dict[str, float | str]] = []
    if use_nli and candidate_pairs:
        text_pairs = [(eligible[i].text, eligible[j].text) for i, j, _ in candidate_pairs]
        nli_results = check_nli_batch(text_pairs, batch_size=16)

    findings: list[ContradictionFinding] = []
    for idx, (i, j, sim) in enumerate(candidate_pairs):
        c1, c2 = eligible[i], eligible[j]
        rule_res = rule_hits.get((i, j))
        nli_res = nli_results[idx] if nli_results else None
        contra_score = float(nli_res["contradiction"]) if nli_res else 0.0
        nli_flagged = nli_res is not None and contra_score >= nli_threshold

        if not rule_res and not nli_flagged:
            continue

        if rule_res and nli_flagged:
            ctype, sev, rule_expl = rule_res
            kind = "nli+rule"
            explanation = f"{rule_expl} (DeBERTa-v3 NLI contradiction score: {contra_score:.0%}.)"
        elif rule_res:
            ctype, sev, explanation = rule_res
            kind = "rule"
        else:
            ctype = "semantic_contradiction"
            sev = "High" if contra_score >= 0.85 else "Medium"
            kind = "nli"
            explanation = (
                f"DeBERTa-v3 NLI flagged these semantically related clauses as conflicting "
                f"({contra_score:.0%} contradiction probability, {sim:.2f} similarity)."
            )

        findings.append(
            ContradictionFinding(
                clause_a_id=c1.id,
                clause_a_page=c1.page,
                clause_a_heading=c1.heading,
                clause_a_text=c1.text,
                clause_b_id=c2.id,
                clause_b_page=c2.page,
                clause_b_heading=c2.heading,
                clause_b_text=c2.text,
                kind=kind,
                conflict_type=ctype,
                severity=sev,
                similarity=round(sim, 4),
                contradiction_score=round(contra_score, 4),
                explanation=explanation,
            )
        )

    findings.sort(
        key=lambda f: (0 if f.severity == "High" else 1, -f.contradiction_score, -f.similarity)
    )
    return findings
