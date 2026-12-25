# Stage 5 — Module 5: Obligation & Deadline Extraction + Summary/Report

## What Was Done
- Built `lexitrace/module5/obligations.py` using spaCy `en_core_web_sm` **with both `parser` and `ner` enabled** (kept separate from Module 1's faster lemmatizer-only instance):
  - Classifies sentences as **`obligation`**, **`prohibition`**, or **`entitlement`** (matching LexDeMod).
  - Extracts **`who`** (grammatical `nsubj`/`nsubjpass`), **`what`** (verb phrase), **`deadline`** (legal timing regex + spaCy `DATE`/`TIME` NER), and **`consequence`** (remedy/breach/penalty clauses).
  - Writes **`"Not stated"`** whenever a field is absent instead of hallucinating or guessing.
  - Extracts document-level **entities** (`parties`, `dates`, `amounts`, `durations`).
- Built `lexitrace/report.py` generating a structured **executive summary** and a downloadable **PDF report** via `reportlab`, clearly marked `"Not legal advice"`.

## 5 Viva Questions
1. **Why does Module 5 enable spaCy's `parser` and `ner` while Module 1 disables them?**
   Module 1 only needs POS-aware lemmatization, whereas Module 5 needs dependency arcs (`nsubj`/`ROOT`) to find *who* performs the action and NER (`ORG`/`DATE`) to extract parties and deadlines.
2. **Why write `"Not stated"` instead of guessing missing deadlines?**
   Legal NLP tools must prioritize honesty and zero hallucination; guessing a deadline could mislead a reviewer into missing a real obligation.
3. **What is deontic modality in LexDeMod?**
   It distinguishes what a party **must do** (`obligation`), **must not do** (`prohibition`), and **may do** (`entitlement`).
4. **How are obligations distinguished from prohibitions?**
   Negative modals (`shall not`, `must not`, `may not`, `agrees not to`) are checked before positive modals (`shall`, `must`, `agrees to`).
5. **What does the downloadable PDF report include?**
   Executive highlights, summary stat table (clauses, risk counts, contradictions, obligations), flagged High/Medium risk clauses with ML/Rule source tags, cross-clause contradictions, and a table of key obligations & deadlines.
