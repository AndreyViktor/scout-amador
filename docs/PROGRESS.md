# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T001: score a game's clips against a list

**Goal:** `scout score-attacks <game> <list.csv>` says which goals and shots on the list have a clip, which don't, and how much is left to watch. The full plan is in [the handoff](handoffs/T001/1-technical_planner.json).

**The list:** a CSV with the columns `time` (`m:ss` or `h:mm:ss`) and `type` (`goal` or `shot`). Other columns, such as a note, are ignored.

**Approximate times:** a time inside a clip has a clip. A time within `scoring.near_s` of one is "near": it is shown with that clip for a person to check, and never counted as found. Anything else has no clip.

**Steps**
1. Failing tests in `tests/test_attack_score.py`.
2. Read the list and match it, in `evaluation/attacks.py`. Combine it with the game's `attacks.csv` in `pipeline/score.py`. Add the command.
3. Run it on go010934 with the four scoreboard goals, from a list in a temporary folder. Write `docs/evidence/T001.md`.
4. Update the docs.

**Checks:** lint, format, test, and the go010934 run against [the evidence](evidence/2026-12-attack-clips.md#one-full-half).

**RED:** `tests/test_attack_score.py::test_each_goal_and_shot_says_which_clip_has_it` fails with `No such command 'score-attacks'`. It passes now, and C2 to C5 have tests in the same file.

**Result:** the command is built, and agrees with the evidence on go010934: [T001](evidence/T001.md). The [review](handoffs/T001/4-reviewer.json) asked for one change, now made: a list with a quote left open is refused with its line, not scored without the goals after it. It waits for a new review.

**Blockers:** none.
