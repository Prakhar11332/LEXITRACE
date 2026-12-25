# Stage 3 — Module 3: Cross-Clause Contradiction Detection

## What Was Done
Built `lexitrace/module3/` combining neural semantics with deterministic legal rules:
- **Step 1 — Pairing (`all-MiniLM-L6-v2`):** Embeds every eligible clause with Sentence-BERT and pairs semantically related clauses (`cosine similarity >= 0.45`) plus any pair matching a rule trigger.
- **Step 2 — NLI (`cross-encoder/nli-deberta-v3-small`):** Runs batched DeBERTa-v3 Natural Language Inference on Apple M5 MPS/CUDA/CPU to score contradiction probability.
- **Step 3 — Rules:** Flags conflicting governing law jurisdictions, conflicting notice/payment/survival/renewal/term durations, conflicting monetary amounts, capped vs. uncapped liability clashes, conflicting effective/expiration dates, and opposite assignment/termination rights.
- Also exposed `check_nli_pair` / `check_nli_batch` so `eval/run_all.py` can evaluate directly on the ContractNLI test split.

## How We Tested It
Ran `detect_contradictions` on a multi-clause planted-contradiction contract and caught all 3 conflicts:
- Clause `[1]` vs `[3]` (`30 days` vs `60 days` notice): DeBERTa-v3 contradiction score **0.9999**.
- Clause `[5]` vs `[6]` (`California` vs `New York` governing law): `nli+rule` (**0.9998**).
- Clause `[2]` vs `[4]` (`$50,000` cap vs `unlimited/uncapped` liability): `nli+rule` (**0.9997**).

## 5 Viva Questions
1. **Why pair clauses with Sentence-BERT before running DeBERTa-v3?**
   Comparing every clause pair with a cross-encoder is $O(n^2)$ and slow on long contracts. Bi-encoder embeddings filter quickly to topically related pairs first.
2. **Why combine NLI with deterministic rules?**
   Neural NLI excels at paraphrased semantic conflicts, while regex rules reliably catch exact number, date, dollar, and state mismatches.
3. **What is the difference between a bi-encoder and a cross-encoder?**
   A bi-encoder embeds each clause independently for fast cosine search; a cross-encoder reads both clauses together with full cross-attention for accurate contradiction detection.
4. **What are the three NLI labels in ContractNLI?**
   `Entailment`, `Contradiction`, and `NotMentioned`.
5. **How does LexiTrace avoid false contradiction alerts on tiny headings?**
   Clauses shorter than 5 words are skipped and NLI scores must exceed the contradiction threshold (`0.65`).
