"""Compare two versions of a legal contract: added, deleted, modified, and material changes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
import re

from lexitrace.module1.pipeline import process_document
from lexitrace.module1.segment import Clause, segment_text

_MONEY_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?|\b(?:USD|EUR|GBP|INR|Rs\.?)\s?\d[\d,]*(?:\.\d{1,2})?", re.IGNORECASE)
_DURATION_RE = re.compile(r"\b\d{1,4}\s*(?:\(\d{1,4}\)\s*)?(?:days?|weeks?|months?|years?)\b", re.IGNORECASE)
_PERCENT_RE = re.compile(r"\b\d{1,3}(?:\.\d+)?%")
_DATE_RE = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    re.IGNORECASE,
)

_MATERIAL_KEYWORDS = (
    "liabilit",
    "indemnif",
    "terminat",
    "non-compete",
    "exclusiv",
    "solicit",
    "payment",
    "fee",
    "price",
    "penalty",
    "liquidated damages",
    "uncapped",
    "unlimited",
    "assign",
    "change of control",
    "intellectual property",
    "ownership",
    "confidential",
    "audit",
    "governing law",
    "arbitrat",
    "warranty",
    "shall not",
    "must",
)


@dataclass
class DiffToken:
    """One word-level diff segment for rich highlighting in the frontend."""

    op: str  # "equal" | "insert" | "delete"
    text: str


@dataclass
class ClauseDiff:
    """Comparison result for a single clause across version 1 and version 2."""

    status: str  # "added" | "deleted" | "modified" | "unchanged"
    clause_id: str
    heading: str
    page_v1: int | None
    page_v2: int | None
    v1_text: str
    v2_text: str
    similarity: float
    material: bool
    change_types: list[str] = field(default_factory=list)
    summary: str = ""
    word_diff: list[DiffToken] = field(default_factory=list)


@dataclass
class VersionComparison:
    """Aggregate report comparing version 1 and version 2 of a contract."""

    v1_name: str
    v2_name: str
    added_count: int
    deleted_count: int
    modified_count: int
    unchanged_count: int
    material_count: int
    diffs: list[ClauseDiff] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _compute_word_diff(old_text: str, new_text: str) -> list[DiffToken]:
    """Produce word-level diff tokens (equal/insert/delete) between two strings."""
    old_words = old_text.split()
    new_words = new_text.split()
    matcher = SequenceMatcher(None, old_words, new_words)
    tokens: list[DiffToken] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            tokens.append(DiffToken(op="equal", text=" ".join(old_words[i1:i2])))
        elif tag == "delete":
            tokens.append(DiffToken(op="delete", text=" ".join(old_words[i1:i2])))
        elif tag == "insert":
            tokens.append(DiffToken(op="insert", text=" ".join(new_words[j1:j2])))
        elif tag == "replace":
            tokens.append(DiffToken(op="delete", text=" ".join(old_words[i1:i2])))
            tokens.append(DiffToken(op="insert", text=" ".join(new_words[j1:j2])))
    return tokens


def _extract_markers(text: str) -> dict[str, list[str]]:
    """Extract monetary amounts, durations, percentages, and dates from text."""
    return {
        "amount": sorted(set(m.group(0).strip() for m in _MONEY_RE.finditer(text))),
        "duration": sorted(set(m.group(0).strip() for m in _DURATION_RE.finditer(text))),
        "percent": sorted(set(m.group(0).strip() for m in _PERCENT_RE.finditer(text))),
        "date": sorted(set(m.group(0).strip() for m in _DATE_RE.finditer(text))),
    }


def _classify_materiality(status: str, old_text: str, new_text: str) -> tuple[bool, list[str], str]:
    """Determine if a clause change is material and explain what changed."""
    if status == "unchanged":
        return False, [], "No changes."

    if status == "added":
        lowered = new_text.lower()
        is_mat = any(k in lowered for k in _MATERIAL_KEYWORDS) or bool(
            _MONEY_RE.search(new_text) or _DURATION_RE.search(new_text) or _DATE_RE.search(new_text)
        )
        reason = "New clause added with binding terms." if is_mat else "New clause added."
        return is_mat, ["clause_added"], reason

    if status == "deleted":
        lowered = old_text.lower()
        is_mat = any(k in lowered for k in _MATERIAL_KEYWORDS) or bool(
            _MONEY_RE.search(old_text) or _DURATION_RE.search(old_text) or _DATE_RE.search(old_text)
        )
        reason = "Existing clause removed (may alter obligations or protections)." if is_mat else "Existing clause removed."
        return is_mat, ["clause_removed"], reason

    # status == "modified"
    old_m = _extract_markers(old_text)
    new_m = _extract_markers(new_text)
    change_types: list[str] = []

    if old_m["amount"] != new_m["amount"]:
        change_types.append("amount")
    if old_m["duration"] != new_m["duration"] or old_m["date"] != new_m["date"]:
        change_types.append("date_or_duration")
    if old_m["percent"] != new_m["percent"]:
        change_types.append("percentage")

    # Detect obligation/negation shifts.
    old_neg = len(re.findall(r"\b(?:not|never|no|without|shall not|must not)\b", old_text.lower()))
    new_neg = len(re.findall(r"\b(?:not|never|no|without|shall not|must not)\b", new_text.lower()))
    if old_neg != new_neg:
        change_types.append("negation_or_obligation")

    old_mod = len(re.findall(r"\b(?:shall|must|may|should)\b", old_text.lower()))
    new_mod = len(re.findall(r"\b(?:shall|must|may|should)\b", new_text.lower()))
    if old_mod != new_mod and "negation_or_obligation" not in change_types:
        change_types.append("obligation_strength")

    if change_types:
        summary = f"Material change detected in: {', '.join(change_types)}."
        return True, change_types, summary

    # Check if only minor wording changed.
    sim = SequenceMatcher(None, _norm(old_text), _norm(new_text)).ratio()
    if sim < 0.72 and any(k in (old_text + " " + new_text).lower() for k in _MATERIAL_KEYWORDS):
        return True, ["substantive_rewrite"], "Substantive rewrite in a key legal provision."
    return False, ["minor_wording"], "Minor wording edit; no core numbers, dates, or modal shifts detected."


def _align_clauses(
    v1_clauses: list[Clause], v2_clauses: list[Clause]
) -> list[tuple[Clause | None, Clause | None, float]]:
    """Align clauses from v1 and v2 using exact match, ID match, and fuzzy similarity."""
    matched_v2: set[int] = set()
    pairs: list[tuple[Clause | None, Clause | None, float]] = []

    v2_by_norm: dict[str, list[int]] = {}
    for j, c in enumerate(v2_clauses):
        v2_by_norm.setdefault(_norm(c.text), []).append(j)

    # Pass 1: exact normalized text matches (fast and exact).
    v1_unmatched: list[int] = []
    v1_map: dict[int, tuple[int, float]] = {}
    for i, c1 in enumerate(v1_clauses):
        key = _norm(c1.text)
        candidates = [j for j in v2_by_norm.get(key, []) if j not in matched_v2]
        if candidates:
            j = candidates[0]
            matched_v2.add(j)
            v1_map[i] = (j, 1.0)
        else:
            v1_unmatched.append(i)

    # Pass 2: match remaining clauses by ID + fuzzy text similarity.
    v2_by_id: dict[str, list[int]] = {}
    for j, c in enumerate(v2_clauses):
        if j not in matched_v2:
            v2_by_id.setdefault(c.id, []).append(j)

    still_unmatched_v1: list[int] = []
    for i in v1_unmatched:
        c1 = v1_clauses[i]
        id_cands = [j for j in v2_by_id.get(c1.id, []) if j not in matched_v2]
        if id_cands:
            best_j = max(
                id_cands,
                key=lambda j: SequenceMatcher(None, _norm(c1.text), _norm(v2_clauses[j].text)).ratio(),
            )
            sim = SequenceMatcher(None, _norm(c1.text), _norm(v2_clauses[best_j].text)).ratio()
            if sim >= 0.45:
                matched_v2.add(best_j)
                v1_map[i] = (best_j, sim)
                continue
        still_unmatched_v1.append(i)

    # Pass 3: global best fuzzy match for renamed/renumbered clauses.
    v2_remaining = [j for j in range(len(v2_clauses)) if j not in matched_v2]
    for i in still_unmatched_v1:
        c1 = v1_clauses[i]
        n1 = _norm(c1.text)
        best_j = -1
        best_sim = 0.0
        for j in v2_remaining:
            if j in matched_v2:
                continue
            n2 = _norm(v2_clauses[j].text)
            # Cheap length ratio filter before expensive SequenceMatcher.
            if min(len(n1), len(n2)) / max(1, max(len(n1), len(n2))) < 0.35:
                continue
            sim = SequenceMatcher(None, n1, n2).ratio()
            if sim > best_sim:
                best_sim = sim
                best_j = j
        if best_j != -1 and best_sim >= 0.55:
            matched_v2.add(best_j)
            v1_map[i] = (best_j, best_sim)

    for i, c1 in enumerate(v1_clauses):
        if i in v1_map:
            j, sim = v1_map[i]
            pairs.append((c1, v2_clauses[j], sim))
        else:
            pairs.append((c1, None, 0.0))

    for j, c2 in enumerate(v2_clauses):
        if j not in matched_v2:
            pairs.append((None, c2, 0.0))

    return pairs


def compare_clauses(
    v1_clauses: list[Clause],
    v2_clauses: list[Clause],
    v1_name: str = "Version 1",
    v2_name: str = "Version 2",
) -> VersionComparison:
    """Compare two lists of segmented Clause objects and produce a VersionComparison."""
    aligned = _align_clauses(v1_clauses, v2_clauses)
    diffs: list[ClauseDiff] = []
    counts = {"added": 0, "deleted": 0, "modified": 0, "unchanged": 0}
    material_count = 0

    for c1, c2, sim in aligned:
        if c1 is None and c2 is not None:
            status = "added"
            material, change_types, summary = _classify_materiality(status, "", c2.text)
            word_diff = [DiffToken(op="insert", text=c2.text)]
            diff = ClauseDiff(
                status=status,
                clause_id=c2.id,
                heading=c2.heading,
                page_v1=None,
                page_v2=c2.page,
                v1_text="",
                v2_text=c2.text,
                similarity=0.0,
                material=material,
                change_types=change_types,
                summary=summary,
                word_diff=word_diff,
            )
        elif c2 is None and c1 is not None:
            status = "deleted"
            material, change_types, summary = _classify_materiality(status, c1.text, "")
            word_diff = [DiffToken(op="delete", text=c1.text)]
            diff = ClauseDiff(
                status=status,
                clause_id=c1.id,
                heading=c1.heading,
                page_v1=c1.page,
                page_v2=None,
                v1_text=c1.text,
                v2_text="",
                similarity=0.0,
                material=material,
                change_types=change_types,
                summary=summary,
                word_diff=word_diff,
            )
        else:
            assert c1 is not None and c2 is not None
            if _norm(c1.text) == _norm(c2.text):
                status = "unchanged"
                material, change_types, summary = False, [], "No changes."
                word_diff = [DiffToken(op="equal", text=c1.text)]
            else:
                status = "modified"
                material, change_types, summary = _classify_materiality(status, c1.text, c2.text)
                word_diff = _compute_word_diff(c1.text, c2.text)
            diff = ClauseDiff(
                status=status,
                clause_id=c2.id or c1.id,
                heading=c2.heading or c1.heading,
                page_v1=c1.page,
                page_v2=c2.page,
                v1_text=c1.text,
                v2_text=c2.text,
                similarity=round(float(sim), 4),
                material=material,
                change_types=change_types,
                summary=summary,
                word_diff=word_diff,
            )

        counts[status] += 1
        if diff.material:
            material_count += 1
        diffs.append(diff)

    # Sort changed clauses first for easier review.
    order = {"modified": 0, "added": 1, "deleted": 2, "unchanged": 3}
    diffs.sort(key=lambda d: (0 if d.material else 1, order[d.status]))

    return VersionComparison(
        v1_name=v1_name,
        v2_name=v2_name,
        added_count=counts["added"],
        deleted_count=counts["deleted"],
        modified_count=counts["modified"],
        unchanged_count=counts["unchanged"],
        material_count=material_count,
        diffs=diffs,
    )


def compare_documents(v1_path: str | Path, v2_path: str | Path) -> VersionComparison:
    """Compare two PDF or DOCX legal documents end-to-end using Module 1."""
    p1, p2 = Path(v1_path), Path(v2_path)
    c1 = process_document(p1)
    c2 = process_document(p2)
    return compare_clauses(c1, c2, v1_name=p1.name, v2_name=p2.name)


def compare_texts(
    v1_text: str,
    v2_text: str,
    v1_name: str = "Version 1",
    v2_name: str = "Version 2",
) -> VersionComparison:
    """Compare two plain-text legal contracts using Module 1's segment_text."""
    return compare_clauses(
        segment_text(v1_text),
        segment_text(v2_text),
        v1_name=v1_name,
        v2_name=v2_name,
    )
