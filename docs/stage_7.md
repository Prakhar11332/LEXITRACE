# Stage 7 — Real Evaluation Suite & Fine-Tuning Colab Notebooks

## What Was Done
- Built **`eval/run_all.py`** to benchmark all 6 modules on real datasets and save results to `eval/results/` (`summary.json` plus per-module JSON files). No numbers are invented and no tuning was done on test splits.
- Created two Google Colab GPU notebooks:
  - `notebooks/finetune_legal_bert.ipynb` — fine-tunes `nlpaueb/legal-bert-base-uncased` on CUAD with a contract-level `GroupShuffleSplit`.
  - `notebooks/finetune_deberta_nli.ipynb` — fine-tunes `microsoft/deberta-v3-small` on ContractNLI `(evidence_span, hypothesis) -> label`.

## Verified Results (`eval/results/summary.json`, 30.4s runtime on Apple M5)
| Module | Dataset | Key Real Metric |
| :--- | :--- | :--- |
| **M1** | CUAD v1 (15 PDF vs TXT) | `avg_CER=0.0531`, `avg_token_recall=0.9964` |
| **M2** | CUAD v1 (contract split, 0 overlap) | `accuracy=0.787`, `macro_f1=0.7751`, `weighted_f1=0.786` |
| **M3** | ContractNLI test (240 pairs, zero-shot) + 5 planted | 3-class acc=`0.6375`, contra F1=`0.6577`, planted=`5/5` |
| **M4** | 25 real CUAD version pairs | P=`0.8491`, R=`1.000`, F1=`0.9184`, material recall=`0.9265` |
| **M5** | LexDeMod test CSV + 79 CUAD contracts | obl/pro F1=`0.716`, deontic F1=`0.7503`, date acc=`0.6835` |
| **M6** | LegalBench-RAG (`cuad` + `contractnli`, 120 q) + 5 unans | R@1=`0.225`, R@3=`0.575`, R@5=`0.800`, abstention=`4/5` |

## 5 Viva Questions
1. **Why is `eval/run_all.py` valuable in an NLP project?**
   It replaces vague demos with repeatable, honest quantitative benchmarks saved to JSON and displayed directly on the Evaluation page.
2. **Why did M3 score 0.6375 on ContractNLI zero-shot vs 5/5 on planted contradictions?**
   `cross-encoder/nli-deberta-v3-small` was trained on general-domain NLI (MNLI/SNLI), not fine-tuned on legal NDAs—which motivates the included `finetune_deberta_nli.ipynb` Colab notebook.
3. **Why is M6's Recall@5 (0.800) much higher than Recall@1 (0.225)?**
   Long CUAD contracts split into dozens of clauses with repeated terms, so the exact target clause often sits in ranks 2–5—why Deep mode retrieves 5 evidence cards for human review.
4. **Why should Legal-BERT and DeBERTa fine-tuning happen in a Colab notebook?**
   Free Colab T4 GPUs accelerate Transformer fine-tuning without locking up a laptop, and the notebooks export drop-in checkpoints.
5. **What does "never tune on test data" mean?**
   Hyperparameters and thresholds must not be adjusted repeatedly to chase higher scores on the held-out test split, otherwise reported metrics lose validity.
