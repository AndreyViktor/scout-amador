# Scout Amador: agent guide

## What this is

An engine that turns a single-camera recording of an amateur football match into tables people can check: players, teams, ball, possession, candidate events, and a queue of doubts. One developer works on it with Claude. There is no app yet.

**Stack:** Python 3.12, uv, RF-DETR, ByteTrack, polars and Parquet, ffmpeg.
**Stage:** MVP engine. Where we are: [docs/status.md](docs/status.md).

## Where to find things

Each topic has one home. Link to it instead of repeating it.

| Need | File |
|---|---|
| Setup and first run | [README.md](README.md) |
| Requirements, principles, metrics | [docs/prd.md](docs/prd.md) |
| Hypotheses, risks, privacy, gates | [docs/risks-and-hypotheses.md](docs/risks-and-hypotheses.md) |
| Stages, caching, modules, stack | [docs/architecture.md](docs/architecture.md) |
| Tables, columns, workspace layout | [docs/data-model.md](docs/data-model.md) |
| What each stage does, and the draft format | [docs/stage-contracts.md](docs/stage-contracts.md) |
| How quality is measured | [docs/evaluation.md](docs/evaluation.md) |
| Milestones and ball experiments | [docs/roadmap.md](docs/roadmap.md) |
| Tasks, each sized for one session, and their state | [docs/TASKS.md](docs/TASKS.md) |
| Running tasks with Flexus, the task runner | [docs/flexus.md](docs/flexus.md) |
| Plan for the current feature | [docs/plans/attack-clips.md](docs/plans/attack-clips.md) |
| Current state and next step | [docs/status.md](docs/status.md) |
| Measured numbers | [docs/evidence/](docs/evidence/README.md) |
| Why each decision was made | [docs/decisions/](docs/architecture.md#all-decisions) |
| What a word means | [docs/glossary.md](docs/glossary.md) |

If a rule in the PRD conflicts with your judgment, the PRD wins. Flag the conflict.

## Repository

```
configs/default.yaml   every setting and its default
src/scout_amador/      the engine; modules are listed in docs/architecture.md
tests/                 no footage needed
notebooks/             training on Colab; they only call the scout command
scripts/import_lab.py  one-off copy of clips and labels from the lab
flexus.yaml            set-up for Flexus, with quality-gates/ and AGENTS.md
data/  models/         footage and weights, never committed. data links to ../scout-amador-data
```

The lab is `../futStAtIstic/`: prototypes and raw results. **Read only.**

## How to work

1. Read `docs/status.md` and the task's row in `docs/TASKS.md`, then the part of the docs it touches. One session does one task.
2. For anything bigger than a small fix, present a plan and wait for a yes.
3. Write the code and its tests. Run `make check`.
4. Update the docs the change touches, the task's state in `docs/TASKS.md`, and `docs/status.md`.

When you run `cat`, send the output to a file and show only the lines that matter.

Flexus, the user's task runner, does the coding tasks. In a session it started, [AGENTS.md](AGENTS.md) changes some of this. In any other session, don't edit anything here while it is running: [how to check](docs/flexus.md#run-tasks).

Agents in `.claude/agents/`: `architect` (plans), `reviewer` (before a commit), `tester` (tests), `debugger` (root causes), `security` (footage, people's data, anything listening on a port).

## Code rules

- **Modules import `core` only.** `pipeline/` and `cli/` combine them. A test checks this.
- **Stages talk through tables.** Only `detect` reads the full video.
- **A stage declares every setting it reads**, or caching goes wrong. Raise its `version` when its output changes.
- **Every table has a schema** in `core/schemas.py`, described in `docs/data-model.md`.
- **Defaults live only in `configs/default.yaml`.**
- Use timestamps for durations, never frame counts alone.
- Raise `ScoutError` for problems the user can fix. Never swallow an exception.
- Public functions have tests.

## Never

- Commit footage, frames, labels or weights, or push anywhere without being asked.
- Send footage anywhere except Claude and GPUs we rent (Colab, serverless L4), or publish it outside the group ([privacy](docs/risks-and-hypotheses.md#privacy)).
- Turn a guess into a fact: unknown ball, uncertain team, unlinked tracklet.
- Tune on holdout games.
- Add `ultralytics` or another AGPL dependency.
- Write a measured number outside `docs/evidence/`.
- Add face recognition or other biometrics. A temporary comparison to settle a doubt is allowed, [within limits](docs/decisions/031-telling-players-apart.md).
- Change the lab.

## Pending decisions

If a task touches one, stop and ask.

| ID | Decision | Blocks |
|---|---|---|
| DP-01 | Notice, legal basis (LGPD), retention, and publishing outside the group. Consent to process the footage is settled | Any pilot, and publishing clips or statistics |
| DP-04 | The object store for production | Production storage |

## Done means

- [ ] `make check` passes.
- [ ] New behaviour has tests, including bad input and missing data.
- [ ] Docs, `docs/TASKS.md` and `docs/status.md` are up to date.
- [ ] A new decision has an ADR, listed in `docs/architecture.md`.
- [ ] A model or tracking change has benchmark results by zone.
