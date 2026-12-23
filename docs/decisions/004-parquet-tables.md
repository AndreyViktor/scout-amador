# ADR-004: Tables are Parquet, manifests are JSON

## Status
Accepted

## Date
2026-12-22

## Context
A full game has about 1.6 million player rows. The lab wrote CSV files, which are slow at that size and carry no types.

## Decision
Tables are Parquet with enforced schemas, listed in [data-model.md](../data-model.md). Manifests and summaries are JSON. We analyse with polars, and DuckDB is available as an optional dependency group. `scout inspect <game> <table> --csv file.csv` exports a table when a person needs to read it.

## Consequences

### Positive
- Small files, fast column reads, and a wrong column fails at once.

### Negative
- You can't open a table in a text editor.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| CSV | No types, and slow and large at full-game size. |
| A database | A server or a lock file to manage, for data that is written once and read in bulk. |
