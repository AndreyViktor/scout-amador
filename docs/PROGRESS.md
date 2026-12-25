# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T119: `scout draft` leaves nothing behind

**Goal:** everything `claude` writes while drafting, temporary files included, goes in the draft's own folder, and that folder is removed after a good draft, a refused one and an interrupted one. The full plan is in [the handoff](handoffs/T119/1-technical_planner.json).

**Steps**
1. Failing tests in `tests/test_draft.py`: the fake `claude` writes temporary files, and none may be left.
2. A `tmp` folder inside the draft's, given to `claude` as `TMPDIR` and `CLAUDE_CODE_TMPDIR`, and named in the prompt.
3. Ctrl+C, `kill` and a closed terminal all stop `claude` first, and then remove the folder. Today the last two leave the folder, and `claude` running.
4. Docs and `docs/evidence/T119.md`.

**Not here:** forcing `claude` to stay in its folder. The prompt asks for it, and only a real draft shows whether that is enough.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session runs the real `claude`.

**State:** built, with [its evidence](evidence/T119.md). Next is the review.

**Blockers:** none.
