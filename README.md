# Scout Amador

Turns a recording of an amateur football match, filmed with one fixed camera, into data you can check: players and teams, the ball, possession, candidate passes and turnovers, and a list of moments worth a second look.

It is an early engine with a command line and no app. **The ball is the weak point:** the stock detector misses most of it, so possession and events are far from complete. Next steps are in the [roadmap](docs/roadmap.md).

## Setup

You need a Mac with Apple silicon, or Linux with an NVIDIA GPU, plus [uv](https://docs.astral.sh/uv/) and ffmpeg.

```bash
brew install uv ffmpeg
make setup
make check
```

The first detection downloads the RF-DETR weights.

## First run

```bash
uv run scout games add friday ~/Videos/friday.mp4 --clip   # --copy also copies the file
uv run scout run friday --overlay
uv run scout inspect friday                                # list the tables
uv run scout inspect friday events
```

If the camera split the recording, give all its files in playing order:

```bash
uv run scout games add friday-game ~/Videos/part1.mp4 ~/Videos/part2.mp4
```

They become one game with one timeline. The order you give is the order used, and the files need the same size and frame rate. Clips and label frames can cross from one file to the next.

The video needs a constant frame rate. Set the vest colours of each game in `data/games/<id>/config.yaml`:

```yaml
teams:
  names: [blue, yellow]
```

Then run it again: only the stages that depend on the colours are redone.

Start with short clips. On an M1 a full game takes hours: [measured speed](docs/evidence/2026-12-mac-speed.md).

## Attack clips

A short clip each time the ball gets near a goal, to watch instead of the whole game:

```bash
uv run scout games add friday-game ~/Videos/friday-game.mp4
uv run scout mark-goals friday-game     # click the corners of each goal mouth, once per video
uv run scout attacks friday-game        # clips and a list in data/games/friday-game/attacks/
uv run scout review-clips friday-game   # say what each clip shows, one click per clip
uv run scout score-attacks friday-game goals.csv   # which goals and shots on your list have a clip
```

A full game takes over an hour on an M1: [first results](docs/evidence/2026-12-attack-clips.md). You can stop it and start it again; it continues where it was. The camera must stay in one place.

## Commands

| Command | Does |
|---|---|
| `scout games add`, `scout games list` | Add a video, in one file or several; list what is there |
| `scout games split` | Give every game in `data/incoming/<date>/` its place, train, tune or holdout: [how](docs/stage-contracts.md#the-split) |
| `scout run <game>` | Analyse it, skipping what is already done |
| `scout review <game>` | Watch the seconds behind each doubt of the last run in the browser, and answer it. The next `scout run` applies the answers about events and teams: [how](docs/stage-contracts.md#reviewing-the-doubts) |
| `scout mark-goals <game>` | Mark the two goals in the browser |
| `scout attacks <game>` | Cut a clip each time the ball gets near a goal |
| `scout review-clips <game>` | Label each clip in the browser |
| `scout score-attacks <game> <list.csv>` | Check which goals and shots on [a list](docs/data-model.md#labels) have a clip |
| `scout score-possession <game> <labels.csv>` | Score who had the ball in the last run against [your labels](docs/data-model.md#labels), by team. With `--players <players.csv>`, by player too |
| `scout score-players <game>` | Score how well the last run follows each person, against [your list of who is who](docs/data-model.md#labels). Prints no names |
| `scout inspect <game> [table]` | Show a table, or save it with `--csv` |
| `scout clean <game>` | List the run folders that no current run uses. With `--remove`, remove them: [what it keeps](docs/stage-contracts.md#cleaning) |
| `scout clip <game> --at 600 --seconds 15` | Cut a clip for labelling, at 30 fps and without sound: [how](docs/stage-contracts.md#cutting-a-clip-for-labelling) |
| `scout moments <game>` | Cut the moments to label in a game of the split, spread evenly over it: [how](docs/stage-contracts.md#the-moments-to-label) |
| `scout label <clip>...` | Review ball labels in the browser, frame by frame or on the clip's video with its game around it: [how](docs/stage-contracts.md#label-tool) |
| `scout draft <clip>...` | Let Opus draft ball labels, skipping clips already drafted. It sends the frames to Claude and uses your subscription |
| `scout import-draft <clip> <csv> --name <model>` | Check and add a model's ball draft |
| `scout export <clip>` | Write the reviewed ball labels and their frames as COCO, to train a box detector. `--format wasb` writes them for WASB |
| `scout training-set` | Write crops of every train game's reviewed labels to `data/training/ball/`, to train the ball detector: [how](docs/stage-contracts.md#training). `--format wasb` writes samples for WASB to `data/training/ball-wasb/` |
| `scout train <set> <new folder>` | Train the model the set is for. Meant for Colab, through the notebook for [RF-DETR Small](notebooks/train_rfdetr.ipynb) or [WASB](notebooks/train_wasb.ipynb), which says what to do |
| `scout bench <clip> --model rfdetr-small@1280` | Score a ball detector, and the tracker on what it finds, on a labelled clip. Repeat `--model` to compare, such as with `rfdetr-small@1280+5tiles`, which looks at [5 overlapping tiles](docs/stage-contracts.md#detect), or with [WASB](docs/evaluation.md#wasb) |
| `scout speed <game>` | Time the detector on this machine: batches, half precision, TensorRT, and the wait for frames. [What it measures](docs/stage-contracts.md#speed-test) |

## More

- [CLAUDE.md](CLAUDE.md): map of the docs, and the rules for working here
- [docs/architecture.md](docs/architecture.md): how it fits together
- [docs/stage-contracts.md](docs/stage-contracts.md): what each step does, and its limits
- [docs/flexus.md](docs/flexus.md): running the tasks with Flexus, the task runner

**Footage shows real people.** Keep it out of git and out of other services. See [privacy](docs/risks-and-hypotheses.md#privacy).
