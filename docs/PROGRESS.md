# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T123: `scout label` shows the ball moving

**Goal:** the label page plays the clip with a few seconds of its game around it and the draft's mark on top, one key confirms the rest as the draft says, and several clips open from one list. The full plan is in [the handoff](handoffs/T123/2-technical_planner.json).

**Steps**
1. Failing tests: the confirmation that keeps each frame's own visibility, the video and where the clip starts in it, and a clip whose game is missing.
2. The video: the seconds before, the clip's own file and the seconds after, joined by the cutters we have. It is made when the page asks for it, in a folder that goes away.
3. The server: one page for each clip, a list of them, and the confirmation.
4. The page, from the prototype in `data/experiments/2026-12-25-video-review/`: video or frames, two loops, slow motion, the mark on top.
5. The docs and `docs/evidence/T123.md`, with what to try by hand.

**Files:** `pipeline/label.py`, `review/label_server/`, `review/made_clips.py` (shared with the doubt page), `cli/main.py`, the settings, and the tests.

**Not here:** choosing clips by game, keeping the videos, and tests of the page in a browser.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** the RED test for C3 is written in `tests/test_label_page.py` and fails with `AttributeError: 'LabelSession' object has no attribute 'confirm_rest'`. Next is the developer.

**Blockers:** none.
