# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T116: `scout export` writes WASB's format

**Goal:** `scout export <clip> --format wasb` turns a clip's reviewed ball labels into a folder that WASB's own reader opens. The full plan is in [the handoff](handoffs/T116/1-technical_planner.json).

**Which format:** WASB has one reader per public dataset, and none of its own. We write what its tennis reader takes: numbered `.jpg` files with a `Label.csv` that has a visibility column. That reader needs frames without gaps, so each stretch of consecutive exported frames gets its own folder.

**Steps**
1. WASB's reader, copied unchanged into `tests/wasb/` with its MIT licence, and a failing test in `tests/test_export.py` that uses it.
2. `labels/export.py` for the content, `pipeline/export.py` for the folder, and `--format` in the command. COCO stays the default and doesn't change.
3. Export clip01 to a temporary folder and read it back.
4. The docs, and `docs/evidence/T116.md`.

**Checks:** diff-check, lint, format, test. No session writes in `data/`.

**State:** built, with tests for C1 to C6, and clip01 exported and read back: [evidence](evidence/T116.md). Next is the review.

**Blockers:** none. pandas isn't installed, so the tests replace its CSV reading with a small stand-in.
