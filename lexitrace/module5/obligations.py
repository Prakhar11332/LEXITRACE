"""Extract obligations (who, what, deadline, consequence) and entities using spaCy parser + NER.

Always writes "Not stated" instead of guessing when a field is absent.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re

import spacy

from lexitrace.module1.segment import Clause

_NLP_FULL = None
NOT_STATED = "Not stated"

_OBLIGATION_RE = re.compile(
    r"\b(shall|must|is\s+required\s+to|are\s+required\s+to|agrees?\s+to|"
    r"will\s+(?:not\s+)?|undertakes?\s+to|is\s+obligated\s+to)\b",
    re.IGNORECASE,
)
_PROHIBITION_RE = re.compile(
    r"\b(shall\s+not|must\s+not|may\s+not|will\s+not|is\s+prohibited\s+from|"
    r"agrees?\s+not\s+to|refrain\s+from)\b",
    re.IGNORECASE,
)
_ENTITLEMENT_RE = re.compile(
    r"\b(may|is\s+entitled\s+to|has\s+the\s+right\s+to|shall\s+have\s+the\s+right\s+to)\b",
    re.IGNORECASE,
)

_NUM_WORD = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty|sixty|ninety|hundred)"
_DUR_CORE = (
    rf"(?:\b{_NUM_WORD}\s*\(\d{{1,4}}\)|\b\d{{1,4}}\s*\(\d{{1,4}}\)|\b\d{{1,4}})\s*"
    r"(?:business\s+|calendar\s+)?(?:days?|weeks?|months?|years?)\b"
)

_DEADLINE_RE = re.compile(
    rf"\b((?:within|no\s+later\s+than|not\s+later\s+than|prior\s+to|before|at\s+least|"
    rf"on\s+or\s+before|for\s+(?:a\s+period\s+of\s+)?|upon|following|after)\s+"
    rf"(?:{_DUR_CORE}|[a-z]+\s+\d{{1,2}},?\s+\d{{4}}|written\s+notice|termination|receipt|expiration|effective\s+date)"
    rf"|{_DUR_CORE}\s+(?:prior\s+written\s+notice|written\s+notice|notice|after|from|following))\b",
    re.IGNORECASE,
)

_CONSEQUENCE_RE = re.compile(
    r"\b((?:otherwise|failing\s+which|if\s+(?:not|either\s+party\s+fails|breach(?:ed|es)?)|"
    r"in\s+the\s+event\s+of\s+(?:a\s+)?(?:breach|default|failure|delay)|"
    r"shall\s+(?:pay|incur|be\s+liable|accrue|forfeit|result\s+in|constitute\s+a\s+breach)|"
    r"may\s+terminate\s+this\s+agreement|late\s+fee|penalty|liquidated\s+damages|interest\s+at|"
    r"injunctive\s+relief|irreparable\s+harm|material\s+breach)[^.;]*)",
    re.IGNORECASE,
)

_MONEY_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d{1,2})?|\b(?:USD|EUR|GBP|INR|Rs\.?)\s?\d[\d,]*(?:\.\d{1,2})?",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+day\s+of\s+"
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december),?\s+\d{4}|"
    r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(_DUR_CORE, re.IGNORECASE)


@dataclass
class ObligationItem:
    """One extracted contractual obligation, prohibition, or entitlement."""

    clause_id: str
    page: int
    heading: str
    modality: str  # "obligation" | "prohibition" | "entitlement"
    who: str
    what: str
    deadline: str
    consequence: str
    sentence: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ContractEntities:
    """Document-level named entities extracted via spaCy NER + legal regex."""

    parties: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    amounts: list[str] = field(default_factory=list)
    durations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _get_full_spacy():
    """Load spaCy en_core_web_sm WITH dependency parser and NER enabled."""
    global _NLP_FULL
    if _NLP_FULL is None:
        _NLP_FULL = spacy.load("en_core_web_sm")
    return _NLP_FULL


def _extract_who(sent) -> str:
    """Find the grammatical subject (nsubj/nsubjpass) performing the obligation."""
    # Prefer the subject attached to a modal/obligation root verb.
    for token in sent:
        if token.dep_ in ("nsubj", "nsubjpass"):
            subtree_tokens = [
                t.text
                for t in token.subtree
                if t.i <= token.i + 4 and t.dep_ != "punct"
            ]
            candidate = " ".join(subtree_tokens).strip(" ,;:")
            # Ignore generic dummy pronouns like "it" or "this".
            if candidate.lower() in {"it", "this", "that", "there", "which"}:
                continue
            if 1 <= len(candidate.split()) <= 8:
                return candidate
    return NOT_STATED


def _extract_what(sent) -> str:
    """Extract the main obligation verb phrase using spaCy dependency parsing."""
    modal_match = _PROHIBITION_RE.search(sent.text) or _OBLIGATION_RE.search(sent.text) or _ENTITLEMENT_RE.search(sent.text)
    if modal_match:
        tail = sent.text[modal_match.start() :].strip()
        # Trim trailing consequence clause if present to keep 'what' focused on the action.
        cons = _CONSEQUENCE_RE.search(tail)
        if cons and cons.start() > 15:
            tail = tail[: cons.start()].strip(" ,;:")
        tail = re.sub(r"\s+", " ", tail).strip(" .;:")
        if len(tail) > 220:
            tail = tail[:220].rsplit(" ", 1)[0] + "..."
        return tail if tail else NOT_STATED

    # Fallback: use the ROOT verb's phrase.
    for token in sent:
        if token.dep_ == "ROOT" and token.pos_ == "VERB":
            span = " ".join(t.text for t in token.subtree).strip(" .;:")
            return span[:220] if span else NOT_STATED
    return NOT_STATED


def _extract_deadline(sent) -> str:
    """Extract explicit deadline/timing phrase from regex or spaCy DATE/TIME NER."""
    m = _DEADLINE_RE.search(sent.text)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")

    date_ents = [ent.text.strip() for ent in sent.ents if ent.label_ in ("DATE", "TIME")]
    # Skip non-deadline generic dates like "today" or lone years unless paired with a preposition.
    meaningful = [
        d for d in date_ents if re.search(r"\d|day|week|month|year|notice|date|end|term", d, re.IGNORECASE)
    ]
    if meaningful:
        return meaningful[0]
    return NOT_STATED


def _extract_consequence(sent_text: str, next_sent_text: str = "") -> str:
    """Extract stated consequence/remedy if present; never guess."""
    m = _CONSEQUENCE_RE.search(sent_text)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")

    if next_sent_text:
        lowered_next = next_sent_text.lower()
        if any(
            k in lowered_next
            for k in (
                "in the event of",
                "failure to",
                "if breached",
                "late fee",
                "liquidated damages",
                "penalty",
                "may terminate",
                "shall be liable",
                "injunctive relief",
            )
        ):
            return re.sub(r"\s+", " ", next_sent_text).strip()[:200]
    return NOT_STATED


def _detect_modality(text: str) -> str | None:
    """Classify sentence modality matching LexDeMod conventions."""
    if _PROHIBITION_RE.search(text):
        return "prohibition"
    if _OBLIGATION_RE.search(text):
        return "obligation"
    if _ENTITLEMENT_RE.search(text):
        return "entitlement"
    return None


def classify_sentence_modality(sentence: str) -> str:
    """Classify any single sentence as obligation, prohibition, entitlement, or none."""
    return _detect_modality(sentence) or "none"


def extract_obligations(clauses: list[Clause]) -> list[ObligationItem]:
    """Extract structured obligations, deadlines, and consequences from Module 1 clauses."""
    if not clauses:
        return []

    nlp = _get_full_spacy()
    items: list[ObligationItem] = []

    for clause in clauses:
        raw_text = re.sub(r"\s+", " ", clause.text).strip()
        if not raw_text:
            continue
        doc = nlp(raw_text)
        sents = list(doc.sents)
        for idx, sent in enumerate(sents):
            sent_text = sent.text.strip()
            if len(sent_text.split()) < 4:
                continue
            modality = _detect_modality(sent_text)
            if modality is None:
                continue

            next_text = sents[idx + 1].text.strip() if idx + 1 < len(sents) else ""
            who = _extract_who(sent)
            what = _extract_what(sent)
            deadline = _extract_deadline(sent)
            consequence = _extract_consequence(sent_text, next_text)

            items.append(
                ObligationItem(
                    clause_id=clause.id,
                    page=clause.page,
                    heading=clause.heading,
                    modality=modality,
                    who=who,
                    what=what,
                    deadline=deadline,
                    consequence=consequence,
                    sentence=sent_text,
                )
            )

    return items


def extract_entities(clauses: list[Clause]) -> ContractEntities:
    """Extract key parties, dates, monetary amounts, and durations across the document."""
    if not clauses:
        return ContractEntities()

    nlp = _get_full_spacy()
    full_text = "\n".join(re.sub(r"\s+", " ", c.text) for c in clauses)
    # Process up to first 60,000 chars for NER speed while scanning full text with regex.
    doc = nlp(full_text[:60000])

    parties: list[str] = []
    seen_parties: set[str] = set()
    for ent in doc.ents:
        if ent.label_ == "ORG":
            cleaned = re.sub(r"\s+", " ", ent.text).strip(" ,.;:()\"'")
            key = cleaned.lower()
            if (
                len(cleaned) >= 3
                and key not in seen_parties
                and key not in {
                    "agreement",
                    "party",
                    "parties",
                    "confidential information",
                    "the effective date",
                    "effective date",
                    "receiving party",
                    "the receiving party",
                    "disclosing party",
                    "the disclosing party",
                }
            ):
                seen_parties.add(key)
                parties.append(cleaned)

    dates = list(dict.fromkeys(re.sub(r"\s+", " ", m.group(0)).strip() for m in _DATE_RE.finditer(full_text)))
    amounts = list(dict.fromkeys(m.group(0).strip() for m in _MONEY_RE.finditer(full_text)))
    durations = list(dict.fromkeys(re.sub(r"\s+", " ", m.group(0)).strip() for m in _DURATION_RE.finditer(full_text)))

    return ContractEntities(
        parties=parties[:12],
        dates=dates[:15],
        amounts=amounts[:15],
        durations=durations[:15],
    )
