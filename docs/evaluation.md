# Evaluation

How quality is measured. Results are in [evidence/](evidence/README.md).

## Splits

Whole games are split before any labelling: **30 train, 5 tune, 5 holdout**.

- **Train:** training labels come only from these.
- **Tune:** choosing settings, thresholds and models. All experiments report on these.
- **Holdout:** scored once, at the end of a milestone. Never used to choose anything.
- The games that clip01, tabela, longer_video and go010934 come from are never in the holdout set, because the engine was built or tuned while looking at them.

## Zones

Report every ball result by zone, never only as an average. In a labelled clip, zones are named time ranges in `labels/meta.json`, such as "far sideline", "in the air", "goalmouth" and "near camera".

## Ball

| Term | Definition |
|---|---|
| **Hit** | A position within 20 px of the label at 1080p, scaled to the frame height. clip01 keeps the lab's 20 px unscaled, so its results stay comparable |
| **Recall** | Hits ÷ labelled frames where the ball is visible |
| **Precision** | Hits ÷ frames where a ball was reported. A ball reported in a frame labelled hidden or out counts as wrong |
| **Best threshold** | The score threshold with the highest F1. It is chosen on the same clip, so it flatters the model slightly |
| **Reachable** | Share of visible balls with any candidate on them: the most a perfect tracker could find |
| **After filters, after cap** | Reachable once the ball stage's filters, and then its cap, have run. The drop is what they cost |

Recall and precision above are for the strongest candidate per frame. A tracker is scored the same way on its `ball` table, plus the share of frames where it says "unavailable".

## Benchmark procedure

```bash
uv run scout bench clip01 --model rfdetr-small@1280
```

1. It runs on the extracted JPEG frames, not on the video, because decoding again can shift results slightly.
2. Results go to the clip's `benchmark/results.json`, with the weights' hash.
3. Copy numbers worth keeping into a new file in `evidence/`.

**A model or tracker goes in only if** it beats the current one on the tune clips, by more than the spread between games, without losing a zone. On one clip, differences of a few points are noise.

**Parity check.** After changing `rfdetr`, `torch` or the detection code, `rfdetr-small@1280` on clip01 must match the lab result within one frame: [figures](evidence/2026-12-detector-benchmark.md).

## Players, events and review

Not measured yet. Definitions to use:
- **Linking:** tracklets per person and wrong joins, on tabela and longer_video. The user plays in these games and is the judge of who is who.
- **Identity:** IDF1 or HOTA, and ID switches per minute.
- **Events:** precision and recall for the event, and separately for its author.
- **Review:** minutes of human work per 60 minutes of video, against today's manual method.

## Blind test for frontier models

To compare models that analyse a clip by themselves:

1. Use the same clips, prompt and effort, and at least two runs each, because results vary.
2. Give each run a new, empty workspace with only what it may see. No labels, earlier results or notes.
3. Turn off web access. Afterwards, check the transcript for reads outside the workspace.
4. Score the ball against reviewed labels. Where only two models agree, call it agreement, not accuracy.
5. The user rules on events and teams. A guess the user confirms counts as correct.
6. Record run time, cost as paid, and list price.
