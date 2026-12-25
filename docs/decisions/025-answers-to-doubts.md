# ADR-025: Every doubt takes yes, no or "I don't know"

## Status
Accepted

## Date
2026-12-25

## Context
The review queue has four kinds of doubt. [ADR-020](020-applying-corrections.md) gave events and teams a format, but the other kinds had none, and nothing could hold "I don't know". Without it, a person who can't tell has to guess or to skip, and a skipped doubt looks like one nobody watched.

## Decision
- **One question for each kind, and the same three answers:** did the ball go from P3 to P7? Are #3 and #9 the same person? Is #5 one of the players? Is there play while the ball isn't seen?
- **"I don't know" is saved, and never becomes a fact.** For an event it is an `event` line with `"after": "unknown"`. The candidate stays, and an earlier yes or no no longer counts.
- **The type of an event isn't asked.** It follows from the teams, as for candidates: the same team is a pass, two teams a turnover, and an unknown team a change of possession.
- **Teams count with any answer.** Seeing a shirt doesn't depend on judging the ball. A team that changes is also said again for the events of that player with a yes in the same queue, so that they don't contradict it.
- **The other three kinds get a `doubt` line,** which points at people by time and place. No stage applies it yet.
- **Clips are made when the page asks,** in a temporary folder that goes when the page is closed.
- **The queue stays as it is while the page is open.** Answers reach the tables in the next `scout run`.

## Consequences

### Positive
- A whole queue can be answered with three keys, without opening the video of the game.
- What was answered and what nobody watched can be told apart.
- Answers about tracks are there for the day a stage can use them.

### Negative
- Saying that two tracks are one person changes nothing yet, and the doubt stays in the queue with its answer.
- "No" about an event means only that the ball didn't go between these two. The page can't point at another person.
- Several doubts can be answered that one team would have settled, because the queue isn't ranked again until the next run.
- The first clip of each doubt takes a moment to make.

### Neutral
- `unknown` was refused before, so no stage had to raise its version.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Different answers for each kind | More keys to learn, and more formats. |
| Keep "I don't know" about an event in a `doubt` line | Only the last `event` line can take back an earlier yes. |
| Ask for the type of the event | It could contradict the teams, and such a line stops the run. |
| Cut all the clips beforehand, into the game's folder | A long wait for clips nobody may watch, and old ones would show the numbers of another run. |
| Leave the other three kinds out of the page | A queue could never be finished, and their answers would be lost. |
