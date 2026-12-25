"""Hybrid BM25 + Sentence-BERT retrieval QA with quoted evidence and abstention.

- No paid API is required for "Exact quotes" mode.
- "Simple explanation" mode is enabled only when OPENAI_API_KEY or GEMINI_API_KEY is set.
- Abstains with "Not found" when retrieval evidence is too weak.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
import re

import numpy as np
from rank_bm25 import BM25Okapi

from lexitrace.module1.segment import Clause
from lexitrace.module3.contradict import get_embed_model

_WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass
class EvidenceItem:
    """One retrieved contract clause/snippet cited as evidence."""

    clause_id: str
    heading: str
    page: int
    quote: str
    full_text: str
    score: float
    bm25_score: float
    dense_score: float
    bm25_rank: int
    dense_rank: int


@dataclass
class QAResponse:
    """Structured answer returned by Module 6."""

    question: str
    mode: str
    depth: str
    answered: bool
    answer: str
    confidence: float
    evidence: list[EvidenceItem] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def has_llm_api_key() -> bool:
    """Return True if an optional LLM API key is configured for simple explanations."""
    return bool(os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY"))


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _best_quote_span(question: str, clause_text: str, max_chars: int = 360) -> str:
    """Pick the most relevant sentence(s) inside a clause as a verbatim quoted snippet."""
    cleaned = re.sub(r"\s+", " ", clause_text).strip()
    if len(cleaned) <= max_chars:
        return cleaned

    q_tokens = set(_tokenize(question))
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    if not sentences:
        return cleaned[:max_chars]

    scored = []
    for idx, sent in enumerate(sentences):
        s_tokens = set(_tokenize(sent))
        overlap = len(q_tokens & s_tokens) / max(1, len(q_tokens))
        scored.append((overlap, idx, sent))
    scored.sort(key=lambda x: (-x[0], x[1]))
    best = scored[0][2].strip()
    if len(best) > max_chars:
        return best[:max_chars].rsplit(" ", 1)[0] + "..."
    return best


class HybridRetriever:
    """In-memory hybrid BM25 + Sentence-BERT index over a contract's clauses."""

    def __init__(self, clauses: list[Clause]):
        self.clauses = clauses
        self.texts = [f"{c.heading}. {c.text}" if c.heading else c.text for c in clauses]
        self.tokenized = [_tokenize(t) for t in self.texts]
        self.bm25 = BM25Okapi(self.tokenized) if self.tokenized else None
        if self.texts:
            embed_model = get_embed_model()
            self.embeddings = embed_model.encode(
                self.texts, normalize_embeddings=True, show_progress_bar=False
            )
        else:
            self.embeddings = np.zeros((0, 384), dtype=np.float32)

    def search(
        self,
        question: str,
        top_k: int = 5,
        depth: str = "Quick",
        rrf_k: int = 60,
    ) -> list[EvidenceItem]:
        """Fuse BM25 lexical ranks and Sentence-BERT cosine ranks via RRF."""
        if not self.clauses or not question.strip():
            return []

        pool_k = min(len(self.clauses), top_k if depth == "Quick" else max(top_k * 3, 12))
        q_tokens = _tokenize(question)
        bm25_scores = np.asarray(self.bm25.get_scores(q_tokens), dtype=float)

        embed_model = get_embed_model()
        q_emb = embed_model.encode([question], normalize_embeddings=True, show_progress_bar=False)[0]
        dense_scores = np.matmul(self.embeddings, q_emb)

        bm25_order = np.argsort(bm25_scores)[::-1]
        dense_order = np.argsort(dense_scores)[::-1]

        bm25_ranks = {int(idx): rank + 1 for rank, idx in enumerate(bm25_order)}
        dense_ranks = {int(idx): rank + 1 for rank, idx in enumerate(dense_order)}

        fused_scores: list[tuple[float, int]] = []
        for idx in range(len(self.clauses)):
            score = 1.0 / (rrf_k + bm25_ranks[idx]) + 1.0 / (rrf_k + dense_ranks[idx])
            if depth == "Deep":
                # Deep mode adds mild lexical+semantic tie-break boosting exact query overlap.
                score += 0.005 * float(dense_scores[idx])
            fused_scores.append((score, idx))

        fused_scores.sort(key=lambda item: -item[0])
        selected = fused_scores[:pool_k]

        items: list[EvidenceItem] = []
        for rrf_score, idx in selected[:top_k]:
            clause = self.clauses[idx]
            items.append(
                EvidenceItem(
                    clause_id=clause.id,
                    heading=clause.heading,
                    page=clause.page,
                    quote=_best_quote_span(question, clause.text),
                    full_text=clause.text,
                    score=round(float(rrf_score), 5),
                    bm25_score=round(float(bm25_scores[idx]), 4),
                    dense_score=round(float(dense_scores[idx]), 4),
                    bm25_rank=bm25_ranks[idx],
                    dense_rank=dense_ranks[idx],
                )
            )
        return items


def _call_optional_llm(question: str, evidence: list[EvidenceItem]) -> str | None:
    """Optionally summarize quoted evidence when GEMINI_API_KEY or OPENAI_API_KEY is set."""
    gemini_key = os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    context = "\n\n".join(
        f"[{e.clause_id}, Page {e.page}]: \"{e.quote}\"" for e in evidence
    )
    prompt = (
        "Answer the user's question in 2-3 simple sentences using ONLY the quoted contract "
        "clauses below. Cite clause IDs in brackets. If the quotes do not answer the question, "
        "reply 'Not found'.\n\n"
        f"Question: {question}\n\nClauses:\n{context}"
    )

    try:
        import requests

        if gemini_key:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={gemini_key}"
            )
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=20,
            )
            resp.raise_for_status()
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

        if openai_key:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                },
                timeout=20,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    return None


def answer_question(
    question: str,
    clauses: list[Clause],
    mode: str = "Exact quotes",
    depth: str = "Quick",
    retriever: HybridRetriever | None = None,
    min_dense_score: float = 0.28,
    min_lexical_overlap: float = 0.15,
) -> QAResponse:
    """Answer a question over contract clauses with verbatim evidence or 'Not found'."""
    if not question.strip() or not clauses:
        return QAResponse(
            question=question,
            mode=mode,
            depth=depth,
            answered=False,
            answer="Not found",
            confidence=0.0,
            evidence=[],
            note="No document text is loaded for this question.",
        )

    index = retriever or HybridRetriever(clauses)
    top_k = 5 if depth == "Deep" else 3
    evidence = index.search(question, top_k=top_k, depth=depth)

    if not evidence:
        return QAResponse(
            question=question,
            mode=mode,
            depth=depth,
            answered=False,
            answer="Not found",
            confidence=0.0,
            evidence=[],
            note="No matching clauses were found.",
        )

    top = evidence[0]
    q_tokens = {
        t
        for t in _tokenize(question)
        if t not in {
            "what", "when", "where", "who", "how", "many", "much", "is", "are",
            "the", "a", "an", "in", "of", "to", "for", "this", "does", "can",
            "any", "do", "per", "agreement", "contract", "document", "clause",
        }
    }
    top_tokens = set(_tokenize(top.full_text + " " + top.heading))
    lexical_overlap = len(q_tokens & top_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0

    # Abstain when both semantic similarity and lexical content overlap are weak.
    weak_evidence = (
        top.dense_score < min_dense_score
        and lexical_overlap < min_lexical_overlap
    ) or top.dense_score < 0.25

    if weak_evidence:
        return QAResponse(
            question=question,
            mode=mode,
            depth=depth,
            answered=False,
            answer="Not found",
            confidence=round(max(0.0, min(1.0, top.dense_score)), 4),
            evidence=[],
            note="Not found — no clause in this document contained sufficiently strong evidence to answer the question.",
        )

    # Filter trailing weak hits so every cited card is meaningful.
    filtered = [
        item
        for item in evidence
        if item.dense_score >= max(0.22, top.dense_score - 0.18) or item.bm25_score > 0
    ]

    note = ""
    if mode == "Simple explanation":
        if has_llm_api_key():
            summary = _call_optional_llm(question, filtered[:3])
            if summary:
                answer_text = summary
            else:
                answer_text = f'"{top.quote}" — Clause [{top.clause_id}], Page {top.page}'
                note = "LLM explanation call failed; showing exact quoted evidence instead."
        else:
            answer_text = f'"{top.quote}" — Clause [{top.clause_id}], Page {top.page}'
            note = "Simple explanation requires GEMINI_API_KEY or OPENAI_API_KEY; showing exact quotes."
    else:
        answer_text = f'"{top.quote}" — Clause [{top.clause_id}], Page {top.page}'

    confidence = round(max(0.0, min(1.0, 0.7 * top.dense_score + 0.3 * lexical_overlap)), 4)
    return QAResponse(
        question=question,
        mode=mode,
        depth=depth,
        answered=True,
        answer=answer_text,
        confidence=confidence,
        evidence=filtered,
        note=note,
    )
