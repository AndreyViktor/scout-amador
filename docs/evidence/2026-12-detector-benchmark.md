# Stock detectors on clip01, and parity with the lab

**Lab benchmark: 2026-12-21. Parity check: 2026-12-22.** Both on the M1 Mac, on the lab's extracted JPEG frames: 247 frames, ball visible in all of them, 20 px rule. Terms are defined in [evaluation.md](../evaluation.md).

**Result:** no stock model is good enough. The best, RF-DETR Small @1280, finds 24% of balls. Near the camera the best models find 84–93%; far away and in the air, 0–11%.

## Lab results

A name without a size uses the model's own default input size.

| Model | Best threshold | Recall | Precision | Reachable | Far sideline (104) | In the air (67) | Goalmouth (33) | Near camera (43) | ms per frame |
|---|---|---|---|---|---|---|---|---|---|
| rfdetr-small@1280 | 0.1 | 24.3% | 48.0% | 40.1% | 11% | 4% | 18% | 93% | 281 |
| rfdetr-medium@1280 | 0.15 | 19.8% | 75.4% | 36.4% | 3% | 4% | 12% | 91% | 299 |
| yolo26m@1280 | 0.05 | 19.4% | 55.8% | 20.2% | 6% | 4% | 9% | 84% | 167 |
| yolo11m@1920 | 0.05 | 16.2% | 69.0% | 16.2% | 3% | 0% | 9% | 79% | 350 |
| yolo11m@1280 | 0.05 | 12.6% | 47.7% | 12.6% | 0% | 0% | 0% | 72% | 160 |
| rfdetr-medium | 0.15 | 6.5% | 24.6% | 14.2% | 0% | 1% | 0% | 35% | 118 |
| rfdetr-small | 0.2 | 4.9% | 37.5% | 12.1% | 0% | 0% | 0% | 28% | 92 |
| yolo11n@1280 | 0.05 | 2.8% | 63.6% | 2.8% | 0% | 0% | 0% | 16% | 45 |
| rfdetr-nano | 0.1 | 2.4% | 2.5% | 9.7% | 1% | 0% | 0% | 12% | 59 |

This is one clip of 8 seconds, so differences of a few points are noise.

## Parity of this engine

`scout bench clip01` with `rfdetr` 1.13.2 gives exactly the lab's hits and misses, at every threshold and in every zone.

| Model | Lab | This engine |
|---|---|---|
| rfdetr-small@1280 | 60 right, 65 wrong, reachable 40.1% | The same |
| rfdetr-medium@1280 | 49 right, 16 wrong, reachable 36.4% | The same |

**What the ball filters cost.** With the default settings, removing fixtures lowers the reachable share for Small from 40.1% to 38.9%, and leaves Medium at 36.4%. The cap of 20 candidates per frame loses nothing. Motion candidates were not part of this.

## Parity of the ported rules

Compared with the prototype's own code, on 2026-12-22:

- **Possession, events, short tracks and ID switches:** the same results on 150 random synthetic games, with 611 events and 47 ID switches among them.
- **Team votes:** the port votes from a saved histogram instead of pixels. It agrees on 3606 of 3628 boxes on clip01 (99.4%) and 2652 of 2691 on tabela (98.6%). Every difference is between a team and no vote, never between two teams.
