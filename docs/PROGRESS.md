# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T108: `scout clip` cuts a clip for labelling

**Goal:** `scout clip <game> --at <second> --seconds <length>` cuts a part of a game at a constant 30 fps and adds it to `data/` as a clip, with the game it came from and its start time. The label tool opens it, and its first frame is the one asked for. The full plan is in [the handoff](handoffs/T108/1-technical_planner.json).

**Steps**
1. A failing test in `tests/test_clip.py`: the command on a small video, then the label tool on the new clip.
2. `video/encode.py`: a cut without sound, at exactly 30 fps, from one file or several.
3. `game.json` gets an optional `cut_from`, with the game and the start time.
4. `pipeline/clip.py` and the command: check the times, cut to a temporary file, add it with `register`.
5. Cut clips from a real recording into a temporary data folder and compare them with the source. Then the docs and `docs/evidence/T108.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED confirmed for C1 in `tests/test_clip.py`: `scout clip` does not exist yet (exit code 2, "No such command 'clip'"). Next: the developer writes the command and the cut, then the tests of C2 to C6.

**Blockers:** none.
