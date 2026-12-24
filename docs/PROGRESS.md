# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T111: `scout draft` runs Opus and imports the result

**Goal:** `scout draft <clip>...` lets Opus 5.6 draft the ball labels of one or more clips, checks each draft with the importer, and skips the clips already drafted. The full plan is in [the handoff](handoffs/T111/1-technical_planner.json).

**How:** each clip gets a temporary folder with nothing but its numbered frames. `claude` runs there with [the command that worked](evidence/2026-12-opus-drafting.md#the-command-that-worked), and a prompt built from the importer's own constants. `read_draft` then accepts or refuses the CSV, as in `scout import-draft`.

**Steps**
1. A failing test in `tests/test_draft.py`, with a fake `claude` on the `PATH`.
2. The `draft` settings, and `labels/drafting.py`: the prompt, and running `claude`.
3. `pipeline/draft.py` and the command: skip, draft, import, and what to do with a refused draft or a run that stops.
4. Docs and `docs/evidence/T111.md`.

**Checks:** lint, format, test. No session runs the real `claude` on a clip: that uses the user's subscription, and is T112.

**State:** RED. `tests/test_draft.py` fails for C3 with `No such command 'draft'`. Next is the `draft` command, `labels/drafting.py` and `pipeline/draft.py`; C1, C2 and C4 to C7 have no test yet.

**Blockers:** none.
