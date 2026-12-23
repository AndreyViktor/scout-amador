# Roof crop, tiling and offline ball tracking

**2026-12-22, lab code, M1 Mac, clip01 (247 labelled frames), stock weights, 20 px rule.**

**Result:** cropping the roof and choosing one path over all candidates found about twice as many balls as taking the top candidate. It did not solve the ball in the air. This is one clip of 8 seconds.

"Top candidate" is the best single score threshold. "Path" is an offline search over all candidates, with gaps filled by straight lines.

| Setup | ms per frame | Candidates per frame | Any candidate on the ball | Top candidate: recall | Path: recall |
|---|---|---|---|---|---|
| RF-DETR Small @1280, full frame | see [benchmark](2026-12-detector-benchmark.md) | 11.9 | 40.1% | 24.3% | 29.6–40.9% |
| RF-DETR Medium @1280, full frame | see [benchmark](2026-12-detector-benchmark.md) | 9.7 | 36.4% | 19.8% | 27.9–29.6% |
| YOLO26m @1280, full frame | see [benchmark](2026-12-detector-benchmark.md) | 0.5 | 20.2% | 19.4% | 19.0% |
| RF-DETR Small, roof cropped, one pass at 2336x608 | 487 | 9.5 | 49.8% | 27.9% | 56.3% |
| RF-DETR Small, roof cropped, 5 tiles enlarged 1.6x | 1565 | 39.0 | 68.0% | 26.3% | 47.8–52.6% |

The ranges come from two settings of the path search: how often a spot may fire before it counts as a fixture, and the largest jump per frame. Results move by up to 11 points between settings, so a single figure here means little.

Recall of the path by zone:

| Setup | Far sideline | In the air | Goalmouth | Near camera |
|---|---|---|---|---|
| Full frame, Small @1280 | 28–31% | 0% | 3–79% | 100% |
| Roof cropped, one pass | 77% | 3% | 42% | 100% |
| Roof cropped, 5 tiles | 50–51% | 10–21% | 48–64% | 91–100% |

**What to keep in mind**
- The path always gave a position, in nearly every frame, so its precision is about equal to its recall. It needs a way to say "unknown".
- The crop removed the top 540 of 1160 px. The labelled ball never goes above 568 px in this clip, so this says nothing about high balls.
- Five tiles, not enlarged, were also run. Only part of that output was kept: 48–51% recall for the path.

## Motion detection

Both Astra and Opus found the long ball in clip01 by comparing frames, where every stock detector failed. It gave Opus 155 of its 247 ball positions. A simple version gave about 184 ball-sized blobs per frame, which is why candidates are capped.

## The path search

The code behind the "Path" column, kept because it is the starting point for experiment E1. `pf` maps each frame to its candidates `(x, y, score)`, and `gt` holds the labelled frames.

```python
def link(pf, minc=0.05, G=15, v=45, gp=0.03, static=0.25, interp=True):
    # static suppression: spots that fire in >static of all frames
    cells = defaultdict(set)
    for f, c in pf.items():
        for x, y, _ in c:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    cells[(int(x // 8) + dx, int(y // 8) + dy)].add(f)
    N = len(gt)
    nodes = [
        (f, x, y, c)
        for f in sorted(pf)
        for x, y, c in pf[f]
        if c >= minc and len(cells[(int(x // 8), int(y // 8))]) <= static * N
    ]
    byf = defaultdict(list)
    for i, n in enumerate(nodes):
        byf[n[0]].append(i)
    best = [0] * len(nodes)
    prev = [-1] * len(nodes)
    for i, (f, x, y, c) in enumerate(nodes):
        b = -0.5
        pv = -1  # cost of starting a new path
        for g in range(1, G + 1):
            for j in byf.get(f - g, ()):
                d = math.hypot(x - nodes[j][1], y - nodes[j][2])
                if d <= v * g:
                    s = best[j] - gp * (g - 1) - 0.3 * d / (v * g)
                    if s > b:
                        b, pv = s, j
        best[i] = b + c + 0.1
        prev[i] = pv
    if not nodes:
        return {}
    i = int(np.argmax(best))
    p = []
    while i >= 0:
        p.append(nodes[i])
        i = prev[i]
    p = p[::-1]
    out = {}
    for a, b in zip(p, p[1:] + [None]):
        out[a[0]] = (a[1], a[2])
        if b and interp:
            for f in range(a[0] + 1, b[0]):
                t = (f - a[0]) / (b[0] - a[0])
                out[f] = (a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]))
    return out
```
