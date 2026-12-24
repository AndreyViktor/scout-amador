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

**State:** RED written for C1: `test_export_wasb_writes_a_folder_wasb_reader_opens` fails because `export` has no `--format`. WASB's reader is in `tests/wasb/`, loaded by `tests/wasb_reader.py`. Next is the developer. C2 to C6 have no test yet.

**Blockers:** none. pandas isn't installed, so the tests replace its CSV reading with a small stand-in.
