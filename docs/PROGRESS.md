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

**State:** implemented, with tests for every criterion, and both clips scored: [evidence](evidence/T214.md). The changes of person and right joins of the lists' own runs match T213's table. Next is the review.

**Blockers:** none. The four doubts in [T213](evidence/T213.md#limits) can still change the score a little.
