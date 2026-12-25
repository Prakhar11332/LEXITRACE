# Stage 4 — Module 4: Contract Version Intelligence

## What Was Done
Built `lexitrace/module4/compare.py`:
- Aligns clauses between Version 1 and Version 2 in three passes: (1) exact normalized match, (2) matching clause ID + fuzzy similarity, (3) global fuzzy match for renumbered clauses.
- Classifies each clause as **`added`**, **`deleted`**, **`modified`**, or **`unchanged`**.
- Generates **word-level diff tokens** (`equal`, `insert`, `delete`) using `difflib.SequenceMatcher` for red/green highlighting in the UI.
- Detects **material changes** by checking shifts in monetary amounts, durations/dates, percentages, negations (`not`, `never`, `without`), obligation strength (`shall`/`must`/`may`), or substantive rewrites of key legal provisions.
- Evaluated against 25 real CUAD contract version pairs (`data/version_pairs/answer_key.json`).

## 5 Viva Questions
1. **Why use a 3-pass clause alignment instead of comparing line by line?**
   Inserting a new clause shifts every line number below it. Clause-level alignment handles insertions, deletions, and renumbering without cascading false diffs.
2. **What distinguishes a material change from a minor wording edit?**
   Changes to amounts, dates, durations, percentages, negations (`shall` → `shall not`), or core legal sections are material; synonym swaps like `"in accordance with"` → `"pursuant to"` are non-material.
3. **How are word-level highlights produced?**
   `difflib.SequenceMatcher` opcodes (`equal`, `delete`, `insert`, `replace`) emit structured `DiffToken` lists that React renders with green/red styling.
4. **Why test Module 4 on edited real CUAD contracts instead of toy strings?**
   Real contracts are 10k–45k characters long with messy formatting, so evaluating on them tests alignment robustness under realistic conditions.
5. **What metric checks whether LexiTrace misses important edits?**
   Recall (and specifically `material_change_recall`) measures what fraction of known planted edits were successfully detected and flagged as material.
