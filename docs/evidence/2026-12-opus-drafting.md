# Opus 5.6 and Astra 6.3 analysing clips

**2026-12-22.** Three blind runs of Opus 5.6 in Claude Code. Each was a fresh session that saw only the clip, the lab's `track.py` and the YOLO weights. For clip01, both models also had the YOLO baseline.

**Result:** Opus did as well as Astra or better on the one clip both analysed, and gave good results on two new clips at low effort. It is fit for drafting clips, not for full games.

| | clip01 | tabela | longer_video |
|---|---|---|---|
| Effort | medium | low | low |
| Clip length | 8.2 s | 49.2 s | 54.0 s |
| The user's verdict | similar to Astra or better | the one-two, the goal and the wide shot all right | mostly right, one pass wrong |
| Ball check | 247 of 247 frames within 20 px of Astra, median gap 1.4 px | 22 of 24 sampled frames on the ball | 21 of 24 sampled frames on the ball |
| Teams | both disputed players right; Astra left them uncertain | not explicitly confirmed | not explicitly confirmed |
| Run time | 13 min 16 s, 10 of them on one stuck command | 13 min 23 s | 17 min 54 s |
| List-price equivalent | $1.33 | $2.10 | $2.05 |
| List price per minute of video | $9.70 | $2.56 | $2.28 |

Astra 6.3 on clip01 took 2 min 23 s and cost $0.83, about $6 per minute of video.

At the low-effort rates, one hour of game would take 16–20 hours and cost about $137–153 at list price. Astra would cost about $373 per hour of game.

**How far to trust this**
- The clip01 ball figure is agreement between two separate runs, not proven accuracy. The user reviewed Astra's path.
- The sampled frames were checked by the session that ran the test, not by the user.
- One run per clip, so we don't know how much results vary.

**What the runs showed**
- **The output format varied.** Three runs gave three table layouts, and longer_video was sampled at 15 fps.
- **Interpolation is where errors sit.** In tabela, 409 of 748 ball positions were interpolated, and both misses in the sample were estimated positions.
- **"Not visible" can hide a chance.** In longer_video the ball had no position from 24 to 31 s, during blue's main attack.
- **Identities hold within one clip.** Opus matched players by eye.
- **`track.py` is weak on new footage.** On tabela it gave 51 tracks for 14 people, took a ceiling fixture for the ball and reported mostly false turnovers. On longer_video, the yellow bibs measured hue 31–38, past the end of its yellow range at 35.

**Not known:** how much of the subscription limit a clip uses, how much results vary between runs, and whether low effort equals medium on the same clip.

Full reports, transcripts and tables are in the lab, under `output/opus_5_6/`.

## The command that worked

Run in an empty workspace holding only what the model may see, with the prompt on standard input. All `CLAUDE*` environment variables were unset first.

```bash
claude -p --model claude-opus-5-6 --effort low --safe-mode \
  --permission-mode acceptEdits --allowedTools "Bash,Read,Write,Edit" \
  --disallowedTools "WebSearch,WebFetch" \
  --max-budget-usd 10 --output-format json < prompt.txt > run.json
```
