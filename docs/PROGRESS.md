# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T107: the game registry and the split

**Goal:** `scout games split` finds every game in `data/incoming/<date>/`, gives each one a place, train, tune or holdout, and saves it in `data/registry.json`. Commands that tune or train then refuse holdout games. The full plan is in [the handoff](handoffs/T107/2-technical_planner.json).

**Steps**
1. A failing test: the command on made-up games, with the exact places worked out by hand.
2. The registry, the games in `incoming/` and the rule, in `storage/games.py`. The rule orders the games by a hash of their date, and keeps the games we have used out of holdout. A saved place never changes.
3. `pipeline/split.py` puts it together, and recognises a holdout game from a workspace: by its files, by where a clip was cut from, or by its id.
4. `scout export`, `scout bench` and the three `scout score-...` commands refuse holdout games.
5. Docs, an ADR and `docs/evidence/T107.md`, with a trial on the real folders that writes only in a temporary one.

**Not here:** the final score on holdout games (T313), adding the games to `data/games/`, and choosing moments (T109).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`, and the repo never says which games are holdout.

**State:** RED written. `test_one_command_gives_every_game_its_place` fails because `scout games split` doesn't exist yet. The other criteria have no test yet. Next is the developer.

**Blockers:** none. The docs say 40 games, but `incoming/` has 48 dated folders. The plan keeps 5 for tune and 5 for holdout, and the rest are train. The user should confirm that before the command runs on the real `data/`.
