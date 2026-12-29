# Running tasks with Flexus

Flexus is the user's own task runner, in `../flexus`. It does the coding tasks in [TASKS.md](TASKS.md), working in this folder. Four Claude Code sessions do each task: one plans it, one writes a test that fails, one writes the code, and one reviews. It runs our checks itself, commits as it goes, and stops when something is off. Why we use it: [ADR-017](decisions/017-flexus.md).

**State:** in use. T001 was the first task, as a pilot.

| File | What it is for |
|---|---|
| `flexus.yaml` | The Flexus version, and the model and effort of each role |
| `quality-gates/project.json` | The checks it runs |
| `AGENTS.md` | Extra rules for its sessions |
| `docs/PROGRESS.md`, `docs/handoffs/`, `docs/history/` | Notes the sessions leave for each other |

## Run tasks

From this folder, with everything committed:

```bash
flexus() { PATH="$HOME/.local/bin:$PATH" ../flexus/.venv/bin/python ../flexus-runtime/scripts/flexus-worktree.py "$@"; }

flexus run --project-dir "$PWD" --harness claude-code --tasks T001 --dry-run         # shows the plan, starts nothing
flexus run --project-dir "$PWD" --harness claude-code --tasks T001                   # uses the Claude subscription
```

`--tasks` takes several IDs. It repeats up to 2 failed sessions per task by itself. `--recoveries N` changes the 2, and 0 turns it off. Each project has one run at a time: a second one here is refused. Runs of other projects don't block it, but they share the usage limit.

When the usage limit runs out, the run stops, and Flexus's scheduler on this Mac continues it after the reset, up to 5 times per run. `--auto-resume N` changes the 5, and 0 turns it off.

**Don't edit or commit here during a run.** It stops when it finds changes it didn't make.

| To | Run |
|---|---|
| See how far it is | `flexus status --project-dir "$PWD"` |
| Follow it in the browser, at http://127.0.0.1:8790 | `(cd ../flexus && .venv/bin/python -B -m panel --project-dir ../scout-amador)` |
| Pause before the next session | `flexus pause --project-dir "$PWD"` |
| Continue after a pause | `flexus run --project-dir "$PWD" --resume` |
| Give up, keeping the commits | `flexus cancel --project-dir "$PWD" --reason scope` |

The page only reads, and only this Mac can open it. If the port is taken, add `--port 8791`.

## What is left for the user

- **`BLOCKED` tasks.** What to do comes after `[AGUARDA_HUMANO]`.
- **Tasks that write to `data/` or need a GPU.** Flexus's sessions can read the footage and labels, but the sandbox stops their commands from changing them. Ask a normal Claude session for those.
- **How strict to be.** In the last column of a task, `[TRIVIAL] reason` skips the plan and the failing test, and `[FLUXO:critical] reason` adds a second reviewer. Only the user may write these.

## After a new version of Flexus

Nothing to do here. `flexus.yaml` names the oldest version this project accepts, and a new run uses the active one. A paused task continues with the version it started with. Raise the number only when the project needs something newer. To stay on one version, write it without `>=`, like `"0.14.0"`; it needs that version's tag.
