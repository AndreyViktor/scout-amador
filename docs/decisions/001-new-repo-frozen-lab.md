# ADR-001: New repo; the lab stays frozen

## Status
Accepted

## Date
2026-12-22

## Context
The prototype grew in `futStAtIstic/`: one long tracking script, a label tool, a benchmark, model weights at the root, and outputs mixed with inputs.

## Decision
We build the engine in a new repo, `scout-amador`. `futStAtIstic/` stays as it is: the lab and the archive. `scripts/import_lab.py` copies what the engine needs, once, and only reads from the lab.

## Consequences

### Positive
- Clean history, with no footage or weights in it.
- Old results stay reproducible with the code that made them.

### Negative
- Two folders to know about.
- Lab fixes don't flow into the engine.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Clean up the lab in place | It would break the scripts that produced our evidence, and carry about 1 GB of files along. |
