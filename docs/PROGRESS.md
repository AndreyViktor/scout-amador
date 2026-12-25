# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T214: scoring tracking and linking against the user's list

**Goal:** `scout score-players <game>` says how often tracking and linking get people right, against `labels/players.json`: tracklets per person, changes of person inside a tracklet, and wrong joins. The full plan is in [the handoff](handoffs/T214/1-technical_planner.json).

**Steps**
1. A failing test: a small scene scored by hand, with one change of person, one right join and one wrong one.
2. Read the list, and find the saved run it was made on, by the frames where its tracklets start and change person.
3. Match the boxes of the last run with that run's, frame by frame, so each box gets a person or none. Then count. Stretches under half a second are ignored, and what the list doesn't know is not judged.
4. The command, which prints tracklet numbers and times but never a name, and writes nothing.
5. Docs and `docs/evidence/T214.md`, with both clips: the run the list was made on, and a new one in a temporary copy.

**Not here:** cutting tracklets by shirt colour (T216), and changing any tracking or linking setting.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED confirmed. `tests/test_player_score.py::test_players_are_scored_on_the_hand_example` fails with `ModuleNotFoundError` for `scout_amador.evaluation.players`, which the next step creates. The tester's handoff is in [2-tester.json](handoffs/T214/2-tester.json). Next is the implementation.

**Blockers:** none. The four doubts in [T213](evidence/T213.md#limits) can still change the score a little.
