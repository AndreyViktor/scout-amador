# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T207: WASB with its published weights, in the benchmark

**Goal:** `scout bench clip01 --model rfdetr-small@1280 --model wasb@900:<weights>` scores WASB next to the detector and keeps both results. WASB runs in the benchmark only. The full plan is in [the handoff](handoffs/T207/2-technical_planner.json).

**Steps**
1. A failing test in `tests/test_bench.py`: the command with an RF-DETR model and a WASB one.
2. `detection/wasb_net.py`: WASB's network, written anew so that the published weights load.
3. `detection/wasb.py`: overlapping windows over the frame, 3 frames at a time, and candidates from the heat.
4. The name `wasb[@<window width>]:<weights>`, which every command but `scout bench` refuses.
5. A run on a temporary copy of clip01. Then the evidence, ADR-028 and the docs.

**Licences, checked first:** the code is MIT. The weights have no licence, and the soccer dataset that WASB's repository points to is for non-commercial research only. So the published weights are for measuring only, as the task says.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** built, with [the evidence](evidence/T207.md). The network gives the first look's figures, and `scout bench` ran both models on a temporary copy of clip01, on the CPU. Next is the review.

**Blockers:** none for this task. Before T305, the user decides whether its training may start from the published weights.
