# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T405: the page that reviews the doubts

**Goal:** `scout review <game>` plays the seconds behind each row of the review queue, with the people in doubt marked, and saves the answer: yes, no or "I don't know". The full plan is in [the handoff](handoffs/T405/1-technical_planner.json).

**Steps**
1. A failing test: on a made-up scene, a yes with two teams makes a `reviewed` turnover in the next run.
2. The format: "unknown" as an answer in `event` lines, and a new `doubt` line for the other kinds, which no stage applies.
3. The clips: made when the page asks, by the overlay, in a temporary folder. A long doubt plays in parts.
4. The session, the server and the page, starting from those of `scout review-clips`, and the command.
5. Docs, an ADR and `docs/evidence/T405.md`, with a trial on every doubt of tabela and longer_video that writes only in a temporary folder.

**Not here:** applying the answers about tracks and stretches without the ball, adding an event that nobody found, pointing at another person, and timing a full review (T406).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** steps 1 to 5 are done, and the RED test passes. What was checked, and the limits, are in [the evidence](evidence/T405.md). The review asked for a change ([R1](handoffs/T405/4-reviewer.json)), and it is made: a team said about one tracklet no longer rewrites an earlier yes about another. Next is the second review.

**Blockers:** none. The page itself can't be opened in a browser from the sandbox, so its buttons and keys wait for a person to try them.
