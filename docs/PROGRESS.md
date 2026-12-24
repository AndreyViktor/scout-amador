# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T117: speed test for an L4

**Goal:** `scout speed <game>` measures, in about 5 minutes on an L4, what half precision, batches and TensorRT save, and how long the GPU waits for frames. It writes one table, and runs on the Mac with what the Mac supports. The full plan is in [the handoff](handoffs/T117/1-technical_planner.json).

**Steps**
1. A failing test: the command writes the expected rows for a small video, with a fake detector.
2. The `speed` settings and table.
3. Batches, half precision and TensorRT in the RF-DETR adapter. What the machine can't do gets a reason instead of a time.
4. `pipeline/speed.py`, which times the real detect loop too, and the command.
5. A real run on a copy of tabela in a temporary folder. Then the docs and `docs/evidence/T117.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** the RED is written in `tests/test_speed.py`. It fails with an ImportError, because `pipeline/speed.py` doesn't exist yet. Next is the developer's implementation, starting with the settings and the table.

**Blockers:** none. The sandbox has no GPU, so the real run there is on the CPU. TensorRT is first tried in T118.
