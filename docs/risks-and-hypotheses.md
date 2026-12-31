# Risks and hypotheses

A strategy hypothesis for discussion. It is not market research or legal advice.

## Two channels, one engine

| Channel | Who adopts and pays | Appeal | Risk |
|---|---|---|---|
| Groups | Organiser and players, per game or by subscription | No hardware, quick to test | Heavy uploads, low willingness to pay, uneven use |
| Venues | The venue offers analysis and resells it or shares income | Regular time slots bring repeat use | Installation, support, contracts and consent |

Order: our own recordings, then a pilot with groups, then one or two venues. What we learn in one channel may not hold in the other.

## Hypotheses

None has been tested yet.

| ID | Hypothesis | Test | Good sign |
|---|---|---|---|
| H1 | Players value individual statistics beyond goals | Show reports of real games to 10–15 players | They want it again and trust the events |
| H2 | Review flags save time without annoying people | Time comparable tasks with and without them, over 3–5 games | Time saved, little fatigue |
| H3 | Teams balanced with data feel fair | Compare suggested and hand-picked teams over 4 weeks | Organisers keep using them |
| H4 | Groups pay for regular processing | A pilot with a real purchase, with 5–10 groups | They pay, and pay again |
| H5 | Venues want to offer it | Interview 5–8 venue managers | Interest in a pilot and its terms |
| H6 | The cost per game leaves a healthy margin | Measure GPU, storage, transcoding and delivery | A workable margin per game |

H6 has a first [estimate](evidence/2026-12-gpu-costs.md), for the GPU only.

**Before a pilot**
- Interview at least 10 organisers and 10 players from different groups.
- Get recordings from other venues and devices. One group's footage can't show that it works elsewhere.
- Record how long today's manual work takes. Without that, H2 and K08 can't be judged.
- Run the pilot for at least four weeks, and test prices only once real costs are known.

## Risk register

This replaces the two older lists, which had different numbers for the same risks.

| ID | Risk | Likelihood | Impact | What we do | Warning sign |
|---|---|---|---|---|---|
| R01 | Player identities swapped in duels | High | High | Leave doubtful stretches unlinked, assisted correction, provenance on every number | Many ID switches |
| R02 | Ball too small or hidden | High | High | Train on our own games, measure by zone, say "unknown" | Low recall far away or in the air |
| R03 | Camera or venue changes | High | High | Settings per game, calibration per video, test on unseen venues | Quality drops outside the usual venue |
| R04 | Lights, blur, poor recordings | Medium | Medium | Filter fixtures, varied training data, warn about quality | Results vary a lot between games |
| R05 | Review takes too long or is ignored | Medium | High | Show only what matters, measure the time | Reviewing takes longer than today's method |
| R06 | Unfair or falsely precise ratings | High | High | Several facets, sample size and confidence; no single score | Players dispute the numbers |
| R07 | GPU and storage cost | Medium | High | One pixel pass, limits, retention, price by minute | High cost per game |
| R08 | Privacy and personal images | High | High | Private by default, notice and legal basis, deletion, legal review | Complaints or removal requests |
| R09 | Sharing rights | Medium | Medium | Permission before publishing, reporting and removal | Clips spread outside the group |
| R10 | Substitutions and team changes | Medium | High | Line-ups by time interval, and doubt that doesn't spread | Statistics on the wrong player |
| R11 | Not enough income | Medium | High | Test real payment before scaling | High use, few purchases |
| R12 | Competition and copying | High | Medium | Focus on this format, any camera, partnerships | A rival offers the same workflow |

R08 was "medium" in the older documents. It is high now, because clips leave the machine and nothing is in writing yet.

## Privacy

**Where we are:** the players consent to the footage being used, as the user confirmed on 2026-12-22. That covers processing it, including on GPUs we rent. It does not cover publishing clips or statistics outside the group. Clips have already been sent to OpenAI (Astra) and Anthropic (Opus).

**Still open for a pilot:** a notice, the legal basis, retention and publishing. This is DP-01 in [CLAUDE.md](../CLAUDE.md#pending-decisions).

**Minimum policy**
- Footage is never committed to git. It stays in OneDrive and on the development machine.
- Footage may go to Claude for drafting, and to GPUs we rent (Colab, serverless L4). It goes to no other service.
- No face recognition or other biometrics. Identity comes from the line-up, the team and tracking. Clothes, height and skin colour may be compared to settle a doubt. Height and skin colour are kept only while the game is analysed, then deleted: [the limits](decisions/031-telling-players-apart.md).
- No number without its origin, and none when confidence is too low.
- No public rankings by default, and no belittling language such as "bad player".
- Players can ask for correction or deletion.
- Before a pilot: a notice, a legal basis under LGPD, purposes, retention and sharing, all reviewed by a Brazilian lawyer.

## Investment gates

| Gate | Decision | Evidence needed | State |
|---|---|---|---|
| D0 Data | Start the POC | Right to use the footage, enough variety, labels | **Partly met.** 40 games, consent to use them, and one labelled clip. More labels come in M1 |
| D1 Feasibility | Continue with tracking and events | Players, ball and pitch can be tracked, with known limits | Open. The ball is not good enough yet |
| D2 Technical value | Build a closed MVP | Review saves time, numbers can be trusted, costs are measured | Open |
| D3 Commercial value | Open a paid pilot | Groups return and really pay | Open |
| D4 Expansion | Test a partner venue | The venue's camera, terms and operation work | Open |

At D2 there are three answers:
- **Go:** the key numbers are useful in normal conditions, review saves work, and the cost looks viable.
- **Pivot:** results hold only for some venues or cameras, so start with those. Or offer tracking, heatmaps and confirmed highlights first.
- **Stop:** identity or the ball can't be tracked in normal conditions, or manual work cancels the gain.
