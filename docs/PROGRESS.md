# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T302: overlapping tiles as a detector

**Goal:** a model name such as `rfdetr-small@1280+5tiles` runs the same model on 5 overlapping tiles side by side, instead of one pass over the full width. `scout bench` scores both on clip01 in one command. The default stays the single pass: T304 decides, with trained weights. The full plan is in [the handoff](handoffs/T302/1-technical_planner.json).

**Steps**
1. A failing test in `tests/test_bench.py`: the command with a single-pass model and a tiled one.
2. `detection/registry.py` reads `+<n>tiles`, from 2 to 9.
3. `detection/tiles.py`: cut the tiles, give boxes in full-frame pixels, and join what two tiles saw of the same thing.
4. Batches and TensorRT for `scout speed`, on tiles too.
5. Run both on a temporary copy of clip01. Then the docs and `docs/evidence/T302.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** done by the developer, waiting for the review. The tiles are in `detection/tiles.py`, the tests in `tests/test_tiles.py`, and the run on clip01 in [the evidence](evidence/T302.md).

**Blockers:** none. The sandbox has no GPU, so the run on clip01 shows that the command works, not which of the two is better.
