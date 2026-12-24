# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T115: `scout export` writes COCO for box detectors

**Goal:** `scout export <clip>` turns a clip's reviewed ball labels into a folder that box detectors can train on: the images and one COCO file. The full plan is in [the handoff](handoffs/T115/2-technical_planner.json).

**Which box:** a square of one fixed size, centred on the label. The size is a setting, in pixels at 1080p, scaled to the frame height. A label holds no size, and one taken from a detector would be a guess that exists only for the balls it already finds.

**Steps**
1. A failing test in `tests/test_export.py`. It reads the export with `supervision`, which is already installed.
2. The `export` setting, `labels/export.py` for the COCO content, and `pipeline/export.py` with the command for the folder.
3. Export clip01 to a temporary folder, and look at the boxes on some frames.
4. ADR-018 for the box, the docs, and `docs/evidence/T115.md`.

**Checks:** lint, format, test. No session writes in `data/`.

**State:** built. `scout export` writes COCO, clip01 was exported to a temporary folder and read back, and ADR-018 and the docs are written: [evidence](evidence/T115.md). Next is the review.

**Blockers:** none.
