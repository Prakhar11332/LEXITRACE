"""Rule-based legal clause segmentation."""

from dataclasses import dataclass
import re

from lexitrace.module1.clean import clean_text
from lexitrace.module1.extract import ExtractedBlock

# Patterns for common legal clause boundaries and headings.
_ARTICLE_SECTION_RE = re.compile(
    r"^((?:ARTICLE|SECTION)\s+(?:\d+(?:\.\d+)*|[IVXLCDM]+))\b([\s.:;\-\u2013\u2014]*)(.*)$",
    re.IGNORECASE,
)
_DOTTED_NUM_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3})+)\.?(?:[\s)\-\u2013\u2014]+(.*))?$")
_TOP_NUM_RE = re.compile(r"^(\d{1,3})[.)](?:[\s\-\u2013\u2014]+(.*))?$")
_ROMAN_TOP_RE = re.compile(r"^([IVXLCDM]{1,6})[.)](?:[\s\-\u2013\u2014]+(.*))?$")
_ALPHA_TOP_RE = re.compile(r"^([A-Z])[.)][\s\-\u2013\u2014]+(.+)$")
_PAREN_MARKER_RE = re.compile(
    r"^(\([a-zA-Z0-9]{1,4}\)|[a-z]\))(?:[\s\-\u2013\u2014]+(.*))?$"
)
_INLINE_HEADING_RE = re.compile(r"^([A-Z][A-Za-z0-9\s/&'\-]{1,45}?)[.:]\s+(.+)$")

_PROSE_STARTERS = {
    "of",
    "in",
    "is",
    "are",
    "was",
    "were",
    "shall",
    "must",
    "may",
    "will",
    "means",
    "does",
    "requires",
    "provides",
    "applies",
    "and",
    "or",
    "to",
    "for",
}

_NON_HEADING_VERBS = {
    "shall",
    "must",
    "may",
    "will",
    "is",
    "are",
    "was",
    "were",
    "means",
    "agrees",
    "agree",
    "acknowledge",
    "acknowledges",
    "represents",
    "warrants",
    "has",
    "have",
    "includes",
    "include",
    "excludes",
    "exclude",
    "consists",
    "consist",
    "comprises",
    "comprise",
    "applies",
    "apply",
    "survives",
    "survive",
}

_TITLE_MINOR_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}

_SINGLE_WORD_LEGAL_HEADINGS = {
    "definitions",
    "confidentiality",
    "indemnification",
    "indemnity",
    "liability",
    "termination",
    "assignment",
    "severability",
    "notices",
    "arbitration",
    "remedies",
    "warranty",
    "warranties",
    "disclaimer",
    "exclusivity",
    "recitals",
    "miscellaneous",
    "general",
    "compensation",
    "payment",
    "fees",
    "ownership",
    "survival",
}


@dataclass
class Clause:
    """Represents one segmented legal clause with display text and cleaned NLP text."""

    id: str
    heading: str
    text: str
    page: int
    clean_text: str


def _is_all_caps_heading(line: str) -> bool:
    """Return True if a short standalone line is written in ALL CAPS like a heading."""
    if not line or len(line) < 3 or len(line) > 80:
        return False
    if not any(ch.isalpha() for ch in line):
        return False
    if line != line.upper():
        return False

    words = line.split()
    if len(words) > 10:
        return False
    # Long all-caps sentences ending in a period are usually disclaimers, not headings.
    if line.endswith(".") and len(words) > 3:
        return False
    return True


def _is_title_case_heading(line: str) -> bool:
    """Return True if a standalone line looks like a Title Case legal heading."""
    cleaned = line.strip().rstrip(":")
    if not cleaned or len(cleaned) < 4 or len(cleaned) > 65:
        return False
    if ":" in cleaned or cleaned[-1] in {".", ",", ";", "?", "!"}:
        return False
    if cleaned.startswith(('"', "'", "\u201c", "\u2018", "(", "By:", "Name:", "Title:")):
        return False

    words = cleaned.split()
    if len(words) > 7:
        return False
    if any(w.lower().strip(".,;:") in _NON_HEADING_VERBS for w in words):
        return False

    if len(words) == 1:
        return words[0].lower() in _SINGLE_WORD_LEGAL_HEADINGS

    # Require all non-minor words to start uppercase and at least one lowercase letter overall.
    if not any(ch.islower() for ch in cleaned):
        return False
    for idx, word in enumerate(words):
        plain = re.sub(r"[^A-Za-z]", "", word)
        if not plain:
            continue
        if idx > 0 and plain.lower() in _TITLE_MINOR_WORDS:
            continue
        if not plain[0].isupper():
            return False
    return True


def _looks_like_heading_title(text: str) -> bool:
    """Return True if trailing text after a clause number looks like a short title."""
    cleaned = text.strip().rstrip(":")
    if not cleaned:
        return False
    # A standalone line ending with a period is usually a complete sentence, not a title.
    if cleaned.endswith("."):
        return False
    words = cleaned.split()
    if len(words) > 7 or len(cleaned) > 70:
        return False
    # Headings rarely start with quotes or contain main clause verbs.
    if cleaned[0] in {'"', "'", "\u201c", "\u2018", "("}:
        return False
    if any(w.lower().strip(".,;:") in _NON_HEADING_VERBS for w in words):
        return False
    return True


def _split_inline_heading(text: str) -> tuple[str, str]:
    """Split an inline heading such as 'Non-Disclosure. The Receiving Party...'."""
    match = _INLINE_HEADING_RE.match(text.strip())
    if not match:
        return "", text.strip()

    candidate_heading = match.group(1).strip()
    rest = match.group(2).strip()
    words = candidate_heading.split()

    if len(words) <= 5 and not any(w.lower() in _NON_HEADING_VERBS for w in words):
        return candidate_heading, rest
    return "", text.strip()


def _classify_marker(kind: str, marker: str, rest: str) -> tuple[str, str, str, str]:
    """Build a standardized boundary tuple for numbered or lettered clauses."""
    if not rest or _looks_like_heading_title(rest):
        return (kind, marker, rest.rstrip(":"), "")
    inline_h, inline_body = _split_inline_heading(rest)
    return (kind, marker, inline_h, inline_body)


def _detect_boundary(
    line: str, force_heading: bool = False
) -> tuple[str, str, str, str] | None:
    """Check if a line starts a new clause or heading.

    Returns (kind, raw_id, heading, body_remainder) or None if it is a body line.
    Kind is one of: 'article', 'top_num', 'sub_num', 'paren', 'heading'.
    """
    stripped = line.strip()
    if not stripped:
        return None

    # 1. Article / Section N (e.g., "ARTICLE 1: DEFINITIONS", "Section 2. Term")
    art_match = _ARTICLE_SECTION_RE.match(stripped)
    if art_match:
        marker = " ".join(art_match.group(1).split()).title()
        separator = art_match.group(2)
        rest = art_match.group(3).strip()

        # Ignore mid-sentence wraps such as "Section 2 of this Agreement...".
        has_separator = any(ch in separator for ch in ".:-\u2013\u2014")
        first_word = rest.split()[0].lower().strip(".,;:") if rest else ""
        if rest and not has_separator and first_word in _PROSE_STARTERS:
            return None
        return _classify_marker("article", marker, rest)

    # 2. Multi-level numbering (e.g., "1.1", "2.1.3")
    dotted_match = _DOTTED_NUM_RE.match(stripped)
    if dotted_match:
        marker = dotted_match.group(1)
        rest = (dotted_match.group(2) or "").strip()
        return _classify_marker("sub_num", marker, rest)

    # 3. Single-level numbering (e.g., "1.", "2)", "2.")
    top_match = _TOP_NUM_RE.match(stripped)
    if top_match:
        marker = top_match.group(1)
        rest = (top_match.group(2) or "").strip()
        return _classify_marker("top_num", marker, rest)

    # 4. Roman numeral headings (e.g., "I. DEFINITIONS", "IV. Term")
    roman_match = _ROMAN_TOP_RE.match(stripped)
    if roman_match:
        marker = roman_match.group(1)
        rest = (roman_match.group(2) or "").strip()
        if not rest or rest[0].isupper():
            return _classify_marker("top_num", marker, rest)

    # 5. Uppercase letter headings (e.g., "A. Scope", "B) Exceptions")
    alpha_match = _ALPHA_TOP_RE.match(stripped)
    if alpha_match:
        marker = alpha_match.group(1)
        rest = alpha_match.group(2).strip()
        return _classify_marker("paren", f"({marker})", rest)

    # 6. Parenthesized sub-clauses (e.g., "(a)", "(b)", "(i)", "a)")
    paren_match = _PAREN_MARKER_RE.match(stripped)
    if paren_match:
        raw_marker = paren_match.group(1)
        marker = raw_marker if raw_marker.startswith("(") else f"({raw_marker[:-1]})"
        rest = (paren_match.group(2) or "").strip()
        return _classify_marker("paren", marker, rest)

    # 7. Unnumbered headings (DOCX Heading style, ALL-CAPS, or standalone Title Case)
    if force_heading or _is_all_caps_heading(stripped) or _is_title_case_heading(stripped):
        return ("heading", "", stripped.rstrip(":"), "")

    return None


def _make_unique_id(base_id: str, seen_counts: dict[str, int]) -> str:
    """Ensure every clause ID is unique even if a marker repeats in a document."""
    count = seen_counts.get(base_id, 0) + 1
    seen_counts[base_id] = count
    if count == 1:
        return base_id
    return f"{base_id}_{count}"


def segment_blocks(blocks: list[ExtractedBlock]) -> list[Clause]:
    """Segment extracted document blocks into a list of Clause dataclasses."""
    clauses: list[Clause] = []
    seen_ids: dict[str, int] = {}

    current_top_id = ""
    current_clause_id = ""
    current_section_heading = ""
    section_counter = 0

    active_id: str | None = None
    active_heading: str = ""
    active_page: int = 1
    active_lines: list[str] = []

    def flush_active() -> None:
        """Finalize the currently buffered clause and append it if it has text."""
        nonlocal active_id, active_heading, active_lines
        if active_id is None:
            return
        body = "\n".join(active_lines).strip()
        if body:
            clauses.append(
                Clause(
                    id=active_id,
                    heading=active_heading,
                    text=body,
                    page=active_page,
                    clean_text=clean_text(body),
                )
            )
        active_id = None
        active_heading = ""
        active_lines = []

    for block in blocks:
        lines = block.text.splitlines()
        for idx, raw_line in enumerate(lines):
            line = raw_line.strip()
            if not line:
                # Split huge unnumbered prose blocks at blank lines so long ToS docs segment cleanly.
                if active_id is not None and sum(len(x) for x in active_lines) >= 900:
                    prev_heading = active_heading
                    flush_active()
                    section_counter += 1
                    active_id = _make_unique_id(f"para_{section_counter}", seen_ids)
                    active_heading = prev_heading
                    active_page = block.page
                continue

            # Only treat the first line of a DOCX heading block as a forced heading.
            force_heading = block.is_heading and idx == 0
            # Do not treat table rows as standalone section headings.
            boundary = (
                None
                if block.style == "Table"
                else _detect_boundary(line, force_heading=force_heading)
            )

            if boundary is not None:
                kind, raw_id, heading, remainder = boundary
                flush_active()

                if kind in ("article", "top_num"):
                    current_top_id = raw_id
                    current_clause_id = raw_id
                    current_section_heading = heading
                    base_id = raw_id
                elif kind == "sub_num":
                    current_clause_id = raw_id
                    base_id = raw_id
                elif kind == "paren":
                    prefix = current_clause_id or current_top_id
                    base_id = f"{prefix}{raw_id}" if prefix else raw_id
                else:  # Unnumbered heading
                    section_counter += 1
                    base_id = f"section_{section_counter}"
                    current_top_id = base_id
                    current_clause_id = base_id
                    current_section_heading = heading

                active_id = _make_unique_id(base_id, seen_ids)
                active_heading = heading or current_section_heading
                active_page = block.page
                if remainder:
                    active_lines.append(remainder)
            else:
                # Attach text appearing before the first heading to a preamble clause.
                if active_id is None:
                    active_id = _make_unique_id("preamble", seen_ids)
                    active_heading = current_section_heading or "Preamble"
                    active_page = block.page
                active_lines.append(line)

    flush_active()
    return clauses


def segment_text(raw_text: str, page: int = 1) -> list[Clause]:
    """Split a plain-text legal string into Clause objects using the same rules."""
    if not raw_text or not raw_text.strip():
        return []
    return segment_blocks([ExtractedBlock(text=raw_text, page=page)])
