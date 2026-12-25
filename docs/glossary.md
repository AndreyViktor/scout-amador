# Glossary

| Term | Meaning |
|---|---|
| **Society** | Brazilian small-sided football on artificial grass, with 5 to 8 players a side. Also "pelada" for a casual game |
| **Tabela** | A one-two: pass and return pass. Also the name of one of our clips |
| **Game** | One match, from one or more video files on a single timeline |
| **Clip** | A short part of a game, used for labelling and tests |
| **Workspace** | The folder with everything about one game or clip |
| **Detection** | A box or position a model found in one frame |
| **Candidate** | A possible ball position. Several per frame; at most one is the ball |
| **Fixture** | Something fixed that looks like a ball, such as a ceiling light |
| **Tracklet** | A stretch of frames where the tracker followed one person without a break. It is cut in two where the shirt changes colour for good. One person usually has several |
| **Track, player** | **Track** is another word for a tracklet. A **player** is the tracklets that linking joined, and has the number of the first one. One person can still be several players, when linking wasn't sure |
| **ID switch** | One person's track continues under another number, or two people's tracks swap |
| **Possession** | A stretch of time where one player is nearest to the ball and close enough to play it |
| **Attack** | A visit of the ball to the region around a goal. It may or may not hold a shot |
| **Candidate event** | A pass or turnover suggested by a rule, for a person to confirm |
| **Uncertain** | The team of a player whose team can't be told |
| **Detected, inferred, reviewed, unavailable** | The four states of a record: [data-model.md](data-model.md#states) |
| **Draft** | Labels proposed by a model, not reviewed yet |
| **Burst** | About one second of consecutive labelled frames |
| **Zone** | A part of a clip or pitch that is scored separately |
| **Lab** | The old `futStAtIstic/` folder: prototypes and raw results. Read only |
