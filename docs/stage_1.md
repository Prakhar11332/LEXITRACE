# Stage 1 — Environment Setup & Real Datasets

## What Was Done
We prepared the repository for all six LexiTrace modules without committing large raw datasets:
- Created `.gitignore` so `data/`, `.venv/`, model binaries, and frontend build artifacts stay out of git.
- Installed the NLP & ML stack in `.venv`: PyTorch (`2.16.0` with Apple M5 MPS GPU acceleration), `transformers`, `sentence-transformers`, `rank-bm25`, `reportlab`, and `sse-starlette`.
- Built `scripts/download_datasets.py` to download real legal datasets into `data/`:
  - **CUAD v1** (`data/cuad/`): `CUAD_v1.json`, `master_clauses.csv`, 200 TXT contracts, and 510 PDFs linked from the Hugging Face cache (Modules 1, 2, 5).
  - **ContractNLI** (`data/contractnli/`): official `train.json`, `dev.json`, `test.json` from Stanford NLP (Module 3).
  - **LexDeMod** (`data/lexdemod/`): official `adobe-research/LexDeMod` repository (Module 5). Note: the earlier URL `abhilashasancheti/LexDeMod` returned 404 because it is hosted under `adobe-research/LexDeMod`.
  - **LegalBench-RAG** (`data/legalbenchrag/`): `cuad.json` and `contractnli.json` benchmarks plus matching corpus files from the official ZeroEntropy Dropbox archive (Module 6).
  - **Version Pairs** (`data/version_pairs/`): 25 contract version pairs generated from real CUAD contracts with exact known edits (`added`, `deleted`, `modified` amounts/durations/wording) recorded in `answer_key.json` (Module 4).

## How We Tested It
Ran `.venv/bin/python scripts/download_datasets.py` and verified all 5 datasets printed `OK`.

## 5 Viva Questions
1. **Why is `data/` added to `.gitignore` instead of committed to Git?**
   Because legal datasets are large (hundreds of MB) and should be fetched reproducibly via a script rather than bloating the Git history.
2. **How do we ensure Module 4 version pairs are realistic without inventing fake contracts?**
   We start from real CUAD commercial contracts and apply tracked, deterministic edits (changing notice days, dollar amounts, adding/deleting clauses) saved in `answer_key.json`.
3. **Why did we symlink CUAD PDFs from the Hugging Face cache into `data/cuad/`?**
   To avoid duplicating hundreds of megabytes on disk while keeping a single predictable path (`data/cuad/full_contract_pdf`) for all scripts.
4. **What does `torch.backends.mps.is_available()` mean on Apple Silicon?**
   It enables PyTorch to run Transformer models (Sentence-BERT and DeBERTa-v3) on the Mac's GPU via Metal Performance Shaders instead of CPU only.
5. **What is the role of `ContractNLI` vs `LegalBench-RAG` in LexiTrace?**
   ContractNLI tests legal Natural Language Inference (Entailment / Contradiction / NotMentioned) for Module 3, while LegalBench-RAG tests snippet-level retrieval precision and recall for Module 6.
