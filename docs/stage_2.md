# Stage 2 — Module 2: Risk Detection (Contract-Level Split, Rules & One-Sided Flags)

## What Was Done
We upgraded `lexitrace/module2/`:
- **`train.py`**: Switched to a **contract-level `GroupShuffleSplit`** (80/20 by contract title, seed `42`) so **zero contracts** appear in both train (`380` contracts, `4,655` clauses) and test (`96` contracts, `1,296` clauses). Saved held-out metrics to `models/risk_model_meta.json` before refitting for inference and saving `models/risk_model.joblib`.
  - Word (1–2 gram) + Character (`char_wb` 3–5 gram) `FeatureUnion` TF-IDF + `CalibratedClassifierCV(LinearSVC(C=0.6, class_weight="balanced"), cv=3)`.
- **`analyze.py`**:
  - Added rule-based **`Indemnity`** and **`Confidentiality`** detection, explicitly tagged with `source="rule"` (and `[Rule-based]` in the explanation) so judges/faculty can tell ML predictions apart from rule matches.
  - Added **one-sidedness detection** (`one_sided`, `one_sided_reason`) flagging unilateral termination, unilateral indemnification, `"sole discretion"`, `"without prior written notice"`, unilateral amendments, broad waivers, and perpetual irrevocable transfers.

## Verified Held-Out Test Metrics (Contract Overlap = 0)
- **Accuracy:** `0.787` | **Macro F1:** `0.775` | **Weighted F1:** `0.786`
- `Assignment`: P `0.788`, R `0.830`, F1 `0.809` (n=112)
- `IP_License`: P `0.738`, R `0.765`, F1 `0.751` (n=166)
- `Liability`: P `0.901`, R `0.742`, F1 `0.814` (n=159)
- `Other`: P `0.802`, R `0.839`, F1 `0.820` (n=460)
- `Payment`: P `0.796`, R `0.838`, F1 `0.816` (n=130)
- `Restrictive`: P `0.696`, R `0.597`, F1 `0.643` (n=134)
- `Termination`: P `0.754`, R `0.793`, F1 `0.773` (n=135)

## 5 Viva Questions
1. **Why must we split CUAD by contract instead of randomly by clause?**
   Clauses from the same contract share identical party names, formatting, and phrasing. A random clause split leaks contract style into the test set and inflates accuracy.
2. **Why combine word n-grams and character n-grams (`char_wb`)?**
   Word 1–2 grams capture legal phrases like `"change of control"`, while character 3–5 grams handle OCR typos, hyphenation, and spelling variants (`licence`/`license`).
3. **Why wrap `LinearSVC` inside `CalibratedClassifierCV`?**
   `LinearSVC` outputs raw margins instead of probabilities. Platt scaling (`sigmoid`) calibrates those margins into true `0–1` probabilities so confidence scores and abstention thresholds are meaningful.
4. **Why are `Indemnity` and `Confidentiality` clearly labeled `source="rule"`?**
   CUAD does not map standalone Confidentiality/Indemnity classes directly into the 6 core ML risk categories, so transparent rule tagging keeps evaluation honest and distinguishes ML from heuristics.
5. **What makes a clause "one-sided" in legal review?**
   Language giving only one party unilateral power (e.g., `"at its sole discretion"`, `"Company may terminate without notice"`, or one-way indemnification) without reciprocal rights.
