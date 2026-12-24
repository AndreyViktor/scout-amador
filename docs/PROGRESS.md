# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T101: a game in several files

**Goal:** `scout games add <game> <file> <file>...` takes a game's files in playing order, and `detect`, `scout mark-goals` and the overlay read them as one timeline. The full plan is in [the handoff](handoffs/T101/1-technical_planner.json).

**How:** `game.json` already holds a list of files, and its frame count is already their sum. What is missing is adding more than one, and a frame reader that carries on from one file to the next. Frame numbers belong to the game, never to one file.

**Steps**
1. A failing test in `tests/test_several_files.py`: the test video cut in two gives the same tables as the whole one.
2. `read_frames` also takes a list of files with their frame counts. `Workspace.videos()` gives that list.
3. `register` and `scout games add` take several files, and refuse ones that don't belong together.
4. `detect`, `mark-goals` and the overlay use `videos()`.
5. `scout attacks` and `scout label` still refuse such a game until T102, before any detection.
6. Check it with the real detector on part of tabela, write `docs/evidence/T101.md`, and update the docs.

**Checks:** lint, format, test, and the run on tabela.

**Blockers:** none.

**State:** RED written in `tests/test_several_files.py`: C1 and C2 fail at `games add` with two files. C3 to C6 have no test yet, and C7 is evidence. Next: the developer.
