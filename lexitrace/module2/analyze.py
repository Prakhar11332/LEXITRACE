"""Predict risk categories, confidence, rule-based Indemnity/Confidentiality,
one-sidedness flags, risk levels, and explanations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import joblib
import numpy as np

from lexitrace.module1.clean import clean_text
from lexitrace.module1.segment import Clause

DEFAULT_MODEL_PATH = Path("models/risk_model.joblib")
_MODEL = None

# Plain-English legal risk summaries for each predicted or rule-based category.
_CATEGORY_DESCRIPTIONS = {
    "Termination": "Governs how and when the contract can be ended, renewed, or exited.",
    "Liability": "Allocates financial responsibility, damages, or liability caps between parties.",
    "Restrictive": "Restricts business freedom through non-compete, exclusivity, or non-solicit terms.",
    "Assignment": "Controls whether contract rights can be transferred or affected by a change of control.",
    "IP_License": "Defines intellectual property ownership transfers or license permissions.",
    "Payment": "Sets financial commitments, revenue sharing, or pricing restrictions.",
    "Indemnity": "Requires one party to defend, reimburse, or hold the other harmless against claims or losses.",
    "Confidentiality": "Restricts disclosure and use of non-public, proprietary, or trade-secret information.",
    "Other": "Standard or informational clause with no primary risk category detected.",
}

_LIABILITY_UNCAPPED_RE = re.compile(
    r"\b(uncapped|unlimited(?:\s+liability)?|liquidated\s+damages|no\s+cap|without\s+cap|without\s+limit(?:ation)?)\b",
    re.IGNORECASE,
)
_LIABILITY_DAMAGES_RE = re.compile(
    r"\b(consequential|indirect\s+damages|punitive\s+damages|special\s+damages)\b",
    re.IGNORECASE,
)
_LIABILITY_EXCLUSION_RE = re.compile(
    r"\b(shall\s+not\s+be\s+liable|not\s+be\s+liable|in\s+no\s+event\s+shall|"
    r"no\s+liability\s+for|excludes?\s+(?:all\s+|any\s+)?liability|disclaims?\s+(?:all\s+|any\s+)?liability|"
    r"neither\s+party\s+shall\s+be\s+liable)\b",
    re.IGNORECASE,
)
_BENIGN_WITHOUT_LIMITATION_RE = re.compile(
    r"\bincluding,?\s+without\s+limitation\b|\bwithout\s+limitation\s+to\s+the\s+foregoing\b",
    re.IGNORECASE,
)
_LIABILITY_CAP_TERMS = (
    "shall not exceed",
    "capped at",
    "aggregate liability",
    "maximum liability",
    "limited to the fees",
    "total liability",
)
_RESTRICTIVE_HIGH_TERMS = (
    "non-compete",
    "noncompete",
    "shall not compete",
    "not compete",
    "exclusivity",
    "exclusive right",
    "most favored nation",
    "shall not solicit",
    "non-solicitation",
    "no-solicit",
    "non-disparagement",
)
_TERMINATION_HIGH_TERMS = (
    "for convenience",
    "without cause",
    "at any time",
    "immediate termination",
    "automatically renew",
    "auto-renew",
)
_IP_HIGH_TERMS = (
    "irrevocable",
    "perpetual",
    "work made for hire",
    "assigns all right",
    "worldwide, royalty-free",
    "all intellectual property",
)
_ASSIGNMENT_HIGH_TERMS = (
    "change of control",
    "without consent",
    "without the consent",
    "may freely assign",
)
_PAYMENT_HIGH_TERMS = (
    "minimum commitment",
    "non-refundable",
    "nonrefundable",
    "late fee",
    "price restriction",
    "most favored",
)

# Rule-based patterns for Indemnity and Confidentiality (explicitly tagged source="rule").
_INDEMNITY_RE = re.compile(
    r"\b(indemnif(?:y|ies|ied|ication)|hold\s+(?:[\w\s]{0,20}\s+)?harmless|"
    r"defend\s+and\s+indemnify|save\s+harmless)\b",
    re.IGNORECASE,
)
_CONFIDENTIALITY_RE = re.compile(
    r"\b(confidential\s+information|non-?disclosure|strict\s+confidence|"
    r"shall\s+not\s+disclose|keep\s+(?:all\s+)?(?:[\w\s]{0,15}\s+)?confidential|"
    r"trade\s+secrets?)\b",
    re.IGNORECASE,
)

# Patterns detecting potentially one-sided / asymmetric contract provisions.
_ONE_SIDED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\bat\s+(?:its|company'?s|provider'?s|licensor'?s)\s+sole\s+discretion\b", re.IGNORECASE),
        "Gives one party unilateral 'sole discretion' without reciprocal approval.",
    ),
    (
        re.compile(r"\bsole\s+and\s+exclusive\s+remedy\b", re.IGNORECASE),
        "Restricts remedies to a single exclusive option.",
    ),
    (
        re.compile(
            r"\b(company|provider|vendor|licensor|disclosing\s+party)\s+may\s+terminate\b"
            r"(?![^.]*either\s+party)",
            re.IGNORECASE,
        ),
        "Appears to allow only one named party to terminate.",
    ),
    (
        re.compile(
            r"\b(customer|client|contractor|receiving\s+party|licensee|employee)\s+"
            r"shall\s+indemnify\b(?![^.]*each\s+party|[^.]*mutual)",
            re.IGNORECASE,
        ),
        "Imposes a unilateral indemnification duty on one party.",
    ),
    (
        re.compile(r"\bmay\s+(?:modify|amend|update|change)\s+this\s+agreement\s+at\s+any\s+time\b", re.IGNORECASE),
        "Allows unilateral modification of agreement terms at any time.",
    ),
    (
        re.compile(r"\bwithout\s+prior\s+(?:written\s+)?notice\b", re.IGNORECASE),
        "Permits action without advance written notice.",
    ),
    (
        re.compile(r"\bfor\s+any\s+reason\s+or\s+no\s+reason\b", re.IGNORECASE),
        "Grants unilateral termination or action for any reason or no reason.",
    ),
    (
        re.compile(r"\b(?:irrevocable|in\s+perpetuity|perpetual)\b.{0,40}\b(?:license|assign|transfer|ownership)\b", re.IGNORECASE),
        "Transfers perpetual or irrevocable rights that cannot easily be reversed.",
    ),
    (
        re.compile(r"\bwaives?\s+(?:all|any)\s+right\b", re.IGNORECASE),
        "Requires a broad waiver of legal rights.",
    ),
]


@dataclass
class ClauseAnalysis:
    """Risk analysis output for a single segmented clause."""

    id: str
    heading: str
    page: int
    text: str
    category: str
    confidence: float
    risk_level: str
    explanation: str
    source: str = "ml"  # "ml" (CUAD-trained model) or "rule" (rule-based Indemnity/Confidentiality)
    one_sided: bool = False
    one_sided_reason: str = ""


def _load_model(model_path: str | Path = DEFAULT_MODEL_PATH):
    """Load and cache the trained scikit-learn risk classification pipeline."""
    global _MODEL
    if _MODEL is None:
        path = Path(model_path)
        if not path.exists():
            raise FileNotFoundError(
                f"Risk model not found at {path}. Run 'python -m lexitrace.module2.train' first."
            )
        _MODEL = joblib.load(path)
    return _MODEL


def _softmax(margins: np.ndarray) -> np.ndarray:
    """Fallback probability helper for uncalibrated linear classifiers."""
    shifted = margins - np.max(margins)
    exp_scores = np.exp(shifted)
    return exp_scores / np.sum(exp_scores)


def _predict_probabilities(pipeline, inputs: list[str]) -> tuple[list[str], np.ndarray]:
    """Return class names and per-clause probability matrix from the fitted pipeline."""
    clf = pipeline.named_steps["clf"]
    classes = [str(c) for c in clf.classes_]
    if hasattr(pipeline, "predict_proba"):
        probs = np.asarray(pipeline.predict_proba(inputs), dtype=float)
    else:
        margins = np.asarray(pipeline.decision_function(inputs), dtype=float)
        probs = np.vstack([_softmax(row) for row in margins])
    return classes, probs


def _detect_one_sided(text: str) -> tuple[bool, str]:
    """Flag clauses that contain unilateral or asymmetric legal language."""
    if not text:
        return False, ""
    lowered = text.lower()
    # Skip if clause explicitly expresses mutuality for termination/indemnity patterns.
    for pattern, reason in _ONE_SIDED_PATTERNS:
        match = pattern.search(text)
        if match:
            if "each party" in lowered and ("indemnif" in reason.lower() or "terminate" in reason.lower()):
                continue
            return True, reason
    return False, ""


def _apply_rule_categories(
    ml_category: str, ml_confidence: float, text: str, heading: str
) -> tuple[str, float, str, list[str]] | None:
    """Detect Indemnity and Confidentiality using transparent rules (labelled source='rule')."""
    combined = f"{heading}\n{text}" if heading else text
    indemnity_hits = sorted({m.group(0).lower() for m in _INDEMNITY_RE.finditer(combined)})
    if indemnity_hits and (ml_category == "Other" or ml_confidence < 0.65):
        return ("Indemnity", 0.90 if len(indemnity_hits) >= 2 else 0.78, "rule", indemnity_hits[:3])

    conf_hits = sorted({m.group(0).lower() for m in _CONFIDENTIALITY_RE.finditer(combined)})
    if conf_hits and (ml_category == "Other" or ml_confidence < 0.55):
        # Do not override clear definitions/exclusions headings unless confidentiality obligation appears.
        is_def = "definition" in heading.lower() and "shall not disclose" not in text.lower()
        if not is_def:
            return ("Confidentiality", 0.85 if "shall not disclose" in text.lower() else 0.72, "rule", conf_hits[:3])

    return None


def _strip_benign_phrases(text: str) -> str:
    """Remove boilerplate like 'including without limitation' before uncapped checks."""
    return _BENIGN_WITHOUT_LIMITATION_RE.sub(" ", text)


def _determine_risk_level(category: str, confidence: float, text: str, one_sided: bool) -> str:
    """Assign High, Medium, or Low risk using category, cues, and one-sidedness."""
    if category == "Other":
        return "Medium" if one_sided else "Low"

    lowered = text.lower()
    cleaned_for_uncap = _strip_benign_phrases(lowered)

    if category == "Indemnity":
        if one_sided or any(
            t in cleaned_for_uncap
            for t in ("without limitation", "any and all", "third party claim", "sole negligence", "uncapped")
        ):
            return "High"
        return "Medium"

    if category == "Confidentiality":
        if any(t in lowered for t in ("perpetual", "indefinitely", "forever", "liquidated damages")):
            return "High"
        return "Medium"

    if category == "Liability":
        is_exclusion = bool(_LIABILITY_EXCLUSION_RE.search(lowered))
        is_cap = any(t in lowered for t in _LIABILITY_CAP_TERMS)
        # Explicit uncapped/unlimited/liquidated damages always remain High (unless phrase was benign).
        if _LIABILITY_UNCAPPED_RE.search(cleaned_for_uncap) or one_sided:
            return "High"
        # Protective exclusions (e.g. "shall not be liable for indirect damages") and caps are Medium.
        if is_exclusion or is_cap:
            return "Medium"
        # Affirmative exposure to consequential/indirect damages (not excluded) is High.
        if _LIABILITY_DAMAGES_RE.search(lowered):
            return "High"
        return "Medium"

    if category == "Restrictive":
        if "non-exclusive" in lowered and not any(
            t in lowered for t in _RESTRICTIVE_HIGH_TERMS
        ):
            return "Low"
        if any(t in lowered for t in _RESTRICTIVE_HIGH_TERMS) or one_sided:
            return "High"
        return "High" if confidence >= 0.55 else "Medium"

    if category == "Termination":
        if any(t in lowered for t in _TERMINATION_HIGH_TERMS) or one_sided:
            return "High"
        return "Medium"

    if category == "IP_License":
        if any(t in lowered for t in _IP_HIGH_TERMS) or one_sided:
            return "High"
        if "non-exclusive" in lowered and "revocable" in lowered:
            return "Low"
        return "Medium"

    if category == "Assignment":
        if any(t in lowered for t in _ASSIGNMENT_HIGH_TERMS) or one_sided:
            return "High"
        return "Medium"

    if category == "Payment":
        if any(t in lowered for t in _PAYMENT_HIGH_TERMS) or one_sided:
            return "High"
        return "Medium"

    return "Medium"


def _top_contributing_terms(
    pipeline, clause_text: str, class_index: int, top_k: int = 3
) -> list[str]:
    """Extract the top word n-grams driving the classifier toward the predicted class."""
    steps = pipeline.named_steps
    if "features" in steps:
        word_vec = steps["features"].transformer_list[0][1]
    elif "tfidf" in steps:
        word_vec = steps["tfidf"]
    else:
        return []

    clf = steps["clf"]
    if hasattr(clf, "coef_"):
        weights = clf.coef_[class_index]
    elif hasattr(clf, "calibrated_classifiers_"):
        fold_coefs = [
            cc.estimator.coef_[class_index] for cc in clf.calibrated_classifiers_
        ]
        weights = np.mean(fold_coefs, axis=0)
    else:
        return []

    vec = word_vec.transform([clause_text])
    feature_names = word_vec.get_feature_names_out()
    word_weights = weights[: len(feature_names)]

    contributions = vec.toarray()[0] * word_weights
    positive_indices = [i for i in np.argsort(contributions)[::-1] if contributions[i] > 0]
    return [str(feature_names[i]) for i in positive_indices[:top_k]]


def _build_explanation(
    category: str,
    risk_level: str,
    confidence: float,
    key_terms: list[str],
    source: str,
    one_sided: bool,
    one_sided_reason: str,
) -> str:
    """Generate a concise explanation including model/rule source and one-sided note."""
    summary = _CATEGORY_DESCRIPTIONS.get(category, "")
    if category == "Other" and not one_sided:
        return summary

    tag = "[Rule-based]" if source == "rule" else "[ML]"
    score_label = "Rule match" if source == "rule" else f"{confidence:.0%} confidence"
    terms_note = f" Key signals: {', '.join(key_terms)}." if key_terms else ""
    sided_note = f" One-sided flag: {one_sided_reason}" if one_sided else ""
    if category == "Other" and one_sided:
        return f"Medium risk flag on standard clause.{sided_note}"
    return f"{tag} {risk_level} {category} risk ({score_label}). {summary}{terms_note}{sided_note}"


def analyze_clauses(
    clauses: list[Clause], model_path: str | Path = DEFAULT_MODEL_PATH
) -> list[ClauseAnalysis]:
    """Classify each Module 1 Clause with ML + rule-based Indemnity/Confidentiality."""
    if not clauses:
        return []

    pipeline = _load_model(model_path)
    inputs = [c.clean_text if c.clean_text else clean_text(c.text) for c in clauses]
    classes, prob_matrix = _predict_probabilities(pipeline, inputs)
    other_idx = classes.index("Other") if "Other" in classes else -1

    results: list[ClauseAnalysis] = []
    for clause, text_input, probs in zip(clauses, inputs, prob_matrix):
        pred_idx = int(np.argmax(probs))
        category = classes[pred_idx]
        confidence = round(float(probs[pred_idx]), 4)
        source = "ml"
        key_terms: list[str] = []

        # Avoid flagging ambiguous boilerplate when confidence is low and 'Other' is close.
        if (
            category != "Other"
            and other_idx != -1
            and confidence < 0.35
            and (confidence - float(probs[other_idx])) < 0.12
        ):
            pred_idx = other_idx
            category = "Other"
            confidence = round(float(probs[other_idx]), 4)

        # Apply transparent rule-based detection for Indemnity and Confidentiality.
        rule_hit = _apply_rule_categories(category, confidence, clause.text, clause.heading)
        if rule_hit is not None:
            category, confidence, source, key_terms = rule_hit
        elif category != "Other":
            key_terms = _top_contributing_terms(pipeline, text_input, pred_idx)

        one_sided, one_sided_reason = _detect_one_sided(clause.text)
        risk_level = _determine_risk_level(category, confidence, clause.text, one_sided)
        explanation = _build_explanation(
            category, risk_level, confidence, key_terms, source, one_sided, one_sided_reason
        )

        results.append(
            ClauseAnalysis(
                id=clause.id,
                heading=clause.heading,
                page=clause.page,
                text=clause.text,
                category=category,
                confidence=confidence,
                risk_level=risk_level,
                explanation=explanation,
                source=source,
                one_sided=one_sided,
                one_sided_reason=one_sided_reason,
            )
        )

    return results
