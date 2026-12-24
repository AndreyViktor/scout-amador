# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T901: cleaning old run folders

**Goal:** `scout clean <game>` lists the run folders that no current run uses, and removes them only with `--remove`. The full plan is in [the handoff](handoffs/T901/1-technical_planner.json).

**Steps**
1. A failing test: the command lists the old folders of a small example and changes nothing.
2. `old_runs` in a new `pipeline/clean.py`. Every record in `runs/` protects its folders, `latest.json` and `latest-attacks.json` included.
3. The `clean` command, with `--remove`.
4. Tests for what must stay: current runs, unfinished folders, and everything when a record is missing or broken.
5. A check on clip01, listing only, and a removal on a copy in a temporary folder. Then the docs and `docs/evidence/T901.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED written for C1 in `tests/test_clean.py`. It fails with `No such command 'clean'` (exit code 2). Next is the developer: `old_runs`, the `clean` command, then tests for C2 to C4, which don't exist yet.

**Blockers:** none.
