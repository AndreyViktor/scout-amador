# WASB with its published weights: a first look

**2026-12-25, M1 Mac's GPU, clip01.** Question: is WASB, as published for soccer, worth adding to the benchmark (T207)?

**Result:** not without training. It almost never finds the ball here.

The share of the 247 balls with a candidate within 20 px, by the least heat a candidate needs:

| Width of each window | Windows per frame | Heat 0.5 | Heat 0.3 | Heat 0.1 | Strongest candidate right | Time per frame |
|---|---|---|---|---|---|---|
| Full frame, 2334 px | 1 | 0% | 0% | 0% | 0 | 53 ms |
| 1300 px | 4 | 1% | 2% | 5% | 2 | 165 ms |
| 900 px | 6 | 3% | 8% | 26% | 0 | 231 ms |
| 640 px | 15 | 2% | 6% | 23% | 6 | 820 ms |

- **Best where our detector is already good:** with 900 px windows and heat 0.1, 70% near the camera, 39% in the goalmouth, 21% in the air and 6% on the far sideline.
- **Licence:** the repository, `nttcom/WASB-SBDT`, is MIT. The weights are linked from it with no licence of their own, and were trained on a public research dataset.

## Limits

- **A script, not `scout bench`.** It uses the authors' network, input size and normalisation, but wasn't checked against the numbers of their paper. A mistake in it could explain part of this.
- **One clip,** enlarged from a screen capture.
- The script, the weights and notes are in `data/experiments/2026-12-25-wasb-clip01/`.
