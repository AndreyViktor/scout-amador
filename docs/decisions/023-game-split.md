# ADR-023: The split follows a hash of the date, and a saved place never changes

## Status
Accepted

## Date
2026-12-25

## Context
[ADR-012](012-evaluation.md) wants whole games split into train, tune and holdout before any labelling. The holdout score is only worth something if nobody chose those games, and nothing was tuned or trained on them. The plan was for 40 games, but there are more dated folders than that, and more games will come.

## Decision
**`scout games split` gives every game in `data/incoming/<date>/` a place and saves it in `data/registry.json`.**

- **By a hash.** The games without a place are ordered by the SHA-256 of their id, the date. The first ones fill holdout, the next fill tune, and all the others are train.
- **Some games are never holdout:** those in `split.never_holdout`, because the engine was built or tuned on them. They can be tune or train.
- **A saved place wins over the hash.** Later games never move an earlier one.
- **Commands that tune or train refuse a holdout game** in `pipeline/`, not in `cli/`, so a notebook that imports the package is stopped too. A clip is recognised by its file, by the game it was cut from, or by its id.
- **The three score commands count as tuning,** because settings are chosen from what they say.
- **The split stays out of git.** The repo never says which games are holdout or tune.

## Consequences

### Positive
- The same games give the same split on any machine, without a seed that somebody could draw again until they like it.
- If the registry is lost, the same command makes it again, if no game came after the first split.

### Negative
- A split made in two steps can differ from one made at once. After a loss, a copy of the registry is safer than a new split.
- Venue, light and month aren't balanced, so tune or holdout may lack one of them.
- The final score needs its own way past the refusal, which T313 has to add on purpose.

### Neutral
- Once tune and holdout are full, every new game is train.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Random, with a seed | The seed can be changed until the split looks good, and one new game would change all places. |
| By hand, for a balance of venues and light | Whoever chooses knows the games. |
| The hash alone, without saved places | One new game could move a labelled train game into holdout. |
| 40 games only, leaving the rest out | More train games cost nothing until they are labelled. |
