# ADR-028: WASB's published weights are for measuring only

## Status
Accepted

## Date
2026-12-26

## Context
E2 asks whether WASB, with its published soccer weights, finds balls that our detector misses. To answer it, `scout bench` has to run that model. What its licences allow was [read first](../evidence/T207.md#licences):

- **The code** is MIT.
- **The weights** have no licence of their own.
- **The soccer dataset** that WASB's repository points to is for non-commercial research only. The repository doesn't say outright that the weights were trained on it, but it names no other.

[ADR-006](006-rf-detr.md) accepts a ball detector of its own only with a permissive licence.

## Decision
- **The published weights are for measuring only,** in the benchmark. They never become a default, nothing in the product comes from them, and they never go into git.
- **`scout bench` is the only command that runs WASB.** `scout run`, `scout attacks` and `scout speed` refuse its name. T209 may change that, for weights we may use.
- **The network is ours, written anew** for WASB's one set-up, with the same names for its parts, so the published weights load. Its file says whose design it is. T305 can train it.
- **Whether T305 may start its training from the published weights is the user's decision.** This ADR doesn't settle it.

## Consequences

### Positive
- E2 can be measured now, with the same rules as the detector.
- No code of theirs, and no new package.

### Negative
- A good result with these weights couldn't be used as it is: it would only say that training WASB is worth it.
- Our network has to be checked against theirs. [The first look's figures](../evidence/T207.md#the-network-is-wasbs) are that check.

### Neutral
- The names in the network follow theirs, not ours.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Copy the authors' network file | The licence allows it, but it is a general HRNet with a settings file, and we need one set-up of it. |
| Use the weights in the product too | They have no licence, and the dataset behind them excludes commercial use. |
| Keep the first look's script and skip the benchmark | It has its own windows and scoring, so its figures can't be compared with the detector's. |
| WASB as a source in the `detect` stage now | Nothing shows yet that it is worth it: that is T209. |
