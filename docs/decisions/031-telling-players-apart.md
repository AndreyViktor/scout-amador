# ADR-031: Clothes, height and skin colour may settle a doubt between players

## Status
Accepted

## Date
2026-12-30

## Context
Linking joins tracklets by position, time, team and torso colour ([ADR-016](016-tracklet-linking.md)). Players of one team wear the same vest, so many doubts stay open. Other things in the picture could help, but the project forbids biometrics, and it wasn't clear what that covers.

The user's view is that height and skin colour aren't biometrics here: at this resolution they can't identify anyone. They only say which of a few players on the pitch a person looks more like.

## Decision
When it isn't clear which player a tracklet belongs to, the engine may compare:

- **Clothes other than the vest:** shorts, socks, boots, and what is worn under the vest.
- **Height,** between people in the same zone of the pitch, where the image has the same scale. This needs no calibration.
- **Skin colour,** as a comparison of the image's colours.

**The limits, for skin colour and height:**
- The comparison is temporary. It settles one doubt, within one game, and neither the values nor the comparison are saved.
- Nothing about skin or race is ever written as a label, in any table, profile or report.
- It is never used to recognise someone in another game.

**Each cue has to earn its place.** They are tried one at a time against the lists of who is who, and only those that lower the errors stay. When it still isn't clear, the doubt goes to a person, as today.

**Face recognition, and anything else that identifies a person by their body, stay forbidden.**

## Consequences

### Positive
- Players of one team can be told apart by more than where they are.

### Negative
- Only two short clips have a list of who is who, so the first test is a sign, not a proof.
- Skin is a few pixels, and shade and blur change its colour. Height misleads when someone bends or is half hidden.
- Stages talk through saved tables, and only `detect` reads the full video. A comparison that isn't saved needs another way to see the pixels, which has to be designed first.

### Neutral
- DP-01, the legal basis for pilots, has to cover this use.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Clothes only | Players may wear the same, and then nothing is left to compare. |
| Save skin colour with the player, like the torso colour | Not needed to settle a doubt, and data about racial origin is sensitive under the LGPD. |
