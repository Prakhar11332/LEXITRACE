# LexiTrace — Unified Legal Document NLP Platform

LexiTrace is an end-to-end LegalTech NLP platform that processes PDF/DOCX contracts, detects risky & one-sided clauses, flags cross-clause contradictions, compares contract versions, extracts obligations/deadlines, answers questions with verbatim quoted evidence, and reports real benchmark evaluations — all locally without paid APIs.

> **Disclaimer:** *Not legal advice.* LexiTrace is an automated document analysis tool for review assistance and academic demonstration.

---

## Architecture (6 Modules)

| Module | Package | What It Does | Core Tech |
| :--- | :--- | :--- | :--- |
| **M1 · Processing** | `lexitrace/module1/` | PDF reading-order extraction, 300 DPI grayscale OCR fallback, header/footer removal, DOCX paragraphs/styles/tables, hierarchical clause segmentation, NFKC + de-hyphenation + lemmatization | PyMuPDF, Tesseract OCR, python-docx, NLTK, spaCy |
| **M2 · Risk Detection** | `lexitrace/module2/` | Contract-level `GroupShuffleSplit` CUAD classifier (7 classes) + explicitly labeled rule-based `Indemnity` & `Confidentiality` + one-sidedness flags | Word+Char TF-IDF (`FeatureUnion`), Calibrated `LinearSVC` |
| **M3 · Contradictions** | `lexitrace/module3/` | Related clause pairing + NLI contradiction scoring + deterministic rules (dates, durations, caps, governing law, assignment/termination conflicts) | Sentence-BERT (`all-MiniLM-L6-v2`), DeBERTa-v3 NLI (`cross-encoder/nli-deberta-v3-small`) |
| **M4 · Version Compare** | `lexitrace/module4/` | 3-pass clause alignment, added/deleted/modified/unchanged detection, word-level diffs, material change flagging | `SequenceMatcher` + legal marker extraction |
| **M5 · Obligations & Report** | `lexitrace/module5/`, `lexitrace/report.py` | Extracts **who, what, deadline, consequence** (`"Not stated"` instead of guessing), entities, executive summary, downloadable PDF report | spaCy (parser + NER enabled), ReportLab |
| **M6 · Evidence-Linked Q&A** | `lexitrace/module6/` | Hybrid BM25 + Sentence-BERT retrieval fused via RRF, Quick/Deep depth, verbatim quoted evidence with clause ID/page, `"Not found"` abstention | `rank-bm25`, Sentence-BERT |

---

## Quick Start

### 1. Download Datasets (gitignored into `data/`)
```bash
.venv/bin/python scripts/download_datasets.py
```
Downloads:
- **CUAD v1** (`data/cuad/`): JSON, CSV, TXT, and symlinked PDFs
- **ContractNLI** (`data/contractnli/`): official Stanford NLP splits
- **LexDeMod** (`data/lexdemod/`): `adobe-research/LexDeMod`
- **LegalBench-RAG** (`data/legalbenchrag/`): `cuad` & `contractnli` benchmarks/corpus
- **Version Pairs** (`data/version_pairs/`): 25 CUAD-derived contract pairs with exact edit answer key

### 2. (Optional) Retrain Module 2
```bash
.venv/bin/python -m lexitrace.module2.train
```

### 3. Run All Real Benchmarks (`eval/results/`)
```bash
HF_HUB_OFFLINE=1 .venv/bin/python eval/run_all.py
```

### 4. Build Frontend & Start Server
*(Requires Node.js — if missing on macOS: `brew install node`)*
```bash
npm --prefix frontend install
npm --prefix frontend run build
.venv/bin/uvicorn lexitrace.api:app --reload
```
Open **http://127.0.0.1:8000**

*(Optional)* Enable `"Simple explanation"` mode on the Ask page by exporting either `GEMINI_API_KEY` or `OPENAI_API_KEY` before launching `uvicorn`. Without a key, `"Exact quotes"` mode works 100% locally and `"Simple explanation"` stays disabled.

### 5. Google Colab Fine-Tuning Notebooks
- `notebooks/finetune_legal_bert.ipynb` — Fine-tune `nlpaueb/legal-bert-base-uncased` on CUAD (contract-level split)
- `notebooks/finetune_deberta_nli.ipynb` — Fine-tune `microsoft/deberta-v3-small` on ContractNLI

---

## Measured Benchmark Results (`eval/results/summary.json`)

| Module | Dataset | Real Observed Score |
| :--- | :--- | :--- |
| **M1** | CUAD v1 (15 PDF vs TXT) | Token Recall **0.9964**, Avg CER proxy **0.0531** |
| **M2** | CUAD v1 (96 held-out contracts, overlap=0) | Accuracy **0.787**, Macro F1 **0.7751**, Weighted F1 **0.786** |
| **M3** | ContractNLI test (240 pairs, zero-shot) + 5 planted | 3-class acc **0.6375**, Contra F1 **0.6577**, Planted **5/5** |
| **M4** | 25 real CUAD version pairs | Precision **0.8491**, Recall **1.000**, F1 **0.9184**, Material Recall **0.9265** |
| **M5** | LexDeMod test CSV + 79 CUAD contracts | Deontic F1 **0.7503** (obl/pro **0.716**), CUAD date acc **0.6835** |
| **M6** | LegalBench-RAG (`cuad` + `contractnli`, 120 queries) | R@1 **0.225**, R@3 **0.575**, R@5 **0.800**, Unanswerable abstained **4/5** |

---

## 5-Minute Faculty Demo Script

1. **0:00 – 0:45 | Home & Legal Theme:** Open `http://127.0.0.1:8000`. Show the 6 integrated modules, toggle Light/Dark mode (ivory paper vs midnight navy), and point out the `"Not legal advice"` disclaimer.
2. **0:45 – 1:45 | Upload & Live SSE Pipeline:** Go to **Upload**, drop any PDF/DOCX (or click `samples/nda.pdf`, which includes a scanned OCR page 3). Watch the live progress bar advance through M1 → M2 → M3 → M5 → M6.
3. **1:45 – 2:30 | Overview & PDF Report:** Review executive highlights, animated Risk/Category charts, extracted entities, and click **Download PDF Report** to show the generated ReportLab brief.
4. **2:30 – 3:15 | Risks, Contradictions & Obligations:** Open **Risks**, show ML vs `[Rule-based]` badges (`Indemnity`/`Confidentiality`) and **One-sided** filter. Click any card to open the **Document Viewer** highlighting the exact clause and page. Glance at **Obligations** to highlight `"Not stated"` honesty when deadlines aren't specified.
5. **3:15 – 4:15 | Compare & Ask (Hybrid RAG):** On **Compare**, upload two contract versions (`data/version_pairs/pair_01/v1.txt` converted or two DOCX/PDF files) to show red/green word-level diffs & material flags. On **Ask**, ask *"What is the governing law?"* (shows exact quote + clickable evidence card), switch search depth to **Deep**, then ask *"What is the employee dental copay?"* to prove honest **`"Not found"`** abstention.
6. **4:15 – 5:00 | Evaluation Page:** Open **Evaluation** to display the live Recharts plots loaded straight from `eval/results/summary.json`, mention the **0 contract overlap** leak-free split in M2, and close by pointing to the two Colab fine-tuning notebooks (`finetune_legal_bert.ipynb`, `finetune_deberta_nli.ipynb`).

---

## Stage Documentation (with Viva Q&A)
- [docs/stage_1.md](docs/stage_1.md) — Datasets & Environment
- [docs/stage_2.md](docs/stage_2.md) — Module 2 (Contract-level split, rules, one-sided flags)
- [docs/stage_3.md](docs/stage_3.md) — Module 3 (SBERT + DeBERTa-v3 contradictions)
- [docs/stage_4.md](docs/stage_4.md) — Module 4 (Version intelligence)
- [docs/stage_5.md](docs/stage_5.md) — Module 5 (Obligations, entities & PDF reports)
- [docs/stage_6.md](docs/stage_6.md) — Module 6 (Hybrid BM25 + SBERT Q&A)
- [docs/stage_7.md](docs/stage_7.md) — Evaluation suite & Colab notebooks
- [docs/stage_8.md](docs/stage_8.md) — FastAPI + React/TypeScript/Tailwind 4 UI
