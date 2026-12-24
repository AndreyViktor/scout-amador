# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T102: clips and label frames from a game in several files

**Goal:** `scout attacks` and `scout label` work on a game in several files. A clip that starts in one file and ends in the next holds the expected source frames, with sound. The full plan is in [the handoff](handoffs/T102/1-technical_planner.json).

**How:** `Workspace.videos()` already gives the files with their frame counts. The clip cutter and the frame extractor take that list, as `read_frames` does. ffmpeg cuts the needed part of each file and joins the parts.

**Steps**
1. A failing test in `tests/test_several_files.py`: the clip of an attack that crosses the join shows the right frames.
2. `cut` and `extract_frames` in `video/encode.py` also take a list of files.
3. `scout attacks` and `scout label` stop refusing such a game, and the one-file helpers in `Workspace` go.
4. Check clips around the join of a recording the GoPro split, write `docs/evidence/T102.md`, and update the docs.

**Checks:** lint, format, test, and the clips from the real recording.

**State:** all four steps are done, and the rest of R1 from [the second review](handoffs/T102/6-reviewer.json) is fixed: a clip that starts after the last picture no longer stops `scout attacks`, with or without sound. Next is the review. What was checked, and the limits, are in [the evidence](evidence/T102.md).

**Blockers:** none.
