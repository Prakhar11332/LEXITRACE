# Stage 6 — Module 6: Evidence-Linked Hybrid RAG Question Answering

## What Was Done
Built `lexitrace/module6/qa.py` requiring **zero paid API**:
- **Hybrid Retrieval:** Combines **BM25 (`rank-bm25`)** exact keyword scoring with **Sentence-BERT (`all-MiniLM-L6-v2`)** semantic cosine similarity, fused with **Reciprocal Rank Fusion (RRF)**: $\text{score} = \frac{1}{k + r_{\text{BM25}}} + \frac{1}{k + r_{\text{dense}}}$ ($k = 60$).
- **Two Search Depths:** `"Quick"` (top-3 focused retrieval) and `"Deep"` (larger candidate pool with dense tie-break scoring, returning up to 5 evidence cards).
- **Two Modes:**
  - `"Exact quotes"` (default, 100% local): quotes the best-matching sentence verbatim with clause ID and page number.
  - `"Simple explanation"`: enabled **only** if `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured in the environment.
- **Abstention:** Returns **`"Not found"`** (`answered=False`) when semantic similarity and lexical overlap are weak, preventing hallucinated answers.

## How We Tested It
- `"What is the governing law?"` → Exact quote from Clause `[5]`, Page 1 (`conf=0.7252`).
- `"What is the maximum liability cap?"` → Exact quote from Clause `[2]`, Page 1 (`conf=0.7239`).
- `"What is the office pet policy for dogs?"` → **`Not found`** (`answered=False`, `conf=0.2668`).

## 5 Viva Questions
1. **Why combine BM25 and dense embeddings instead of using only one?**
   BM25 excels at exact legal terms, clause numbers, and dollar values, while Sentence-BERT captures paraphrased meanings. Hybrid RRF gets the best of both.
2. **How does Reciprocal Rank Fusion (RRF) combine two incompatible score scales?**
   BM25 scores are unbounded while cosine similarity is in `[-1, 1]`. RRF uses ranks (`1/(k + rank)`) instead of raw scores, so neither scale dominates.
3. **Why does LexiTrace return `"Not found"` on weak matches?**
   To prevent hallucinations when a user asks about something absent from the contract (e.g., pet policy in an NDA).
4. **Why is `"Exact quotes"` mode safe for legal review without an LLM?**
   Every word shown comes verbatim from the uploaded contract with its clause ID and page number for direct human verification.
5. **What does `"Deep"` search depth change?**
   It widens the candidate pool before ranking, adds a dense similarity tie-break, and surfaces up to 5 cited evidence cards instead of 3.
