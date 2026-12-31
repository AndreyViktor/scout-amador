# ADR-031: Clothes, height and skin colour may settle a doubt between players

## Status
Accepted

## Date
2026-12-30

## Context
Linking joins tracklets by position, time, team and torso colour ([ADR-016](016-tracklet-linking.md)). Players of one team wear the same vest, so many doubts stay open. Other things in the picture could help, but the project forbids biometrics, and it wasn't clear what that covers.

The user's view is that height and skin colour aren't biometrics here: at this resolution they can't identify anyone. They only say which of a few players on the pitch a person looks more like.

## Decision
While a game is analysed, the engine may keep a temporary profile of each player, made from many frames, and compare it with a tracklet when it isn't clear whose it is. The profile may have:

- **Clothes other than the vest:** shorts, socks, boots, and what is worn under the vest.
- **Height,** between people in the same zone of the pitch, where the image has the same scale. This needs no calibration.
- **Skin colour,** as a colour measured in the image, never as a category.

**The cues have an order, from the most reliable to the least.** The next one is used only while the answer isn't clear:

1. Position, time and vest colour, as today.
2. Shorts, then the other clothes.
3. Height in the same zone.
4. Skin colour.

- The engine stops when one player is clearly ahead of the others.
- A later cue can't overrule an earlier one. If two clearly disagree, it is a doubt for a person.
- The order is a first guess. The test below can change it.
- A profile is made only from stretches where the engine is sure who it is. Otherwise one wrong join would spoil it.

**The limits, for skin colour and height:**
- They are kept only while the game is analysed, which ends when its doubts are answered. Then they are deleted. They stay apart from the game's tables, and never go into a report, an export or a player's lasting profile.
- Nothing about skin or race is ever written as a label, anywhere.
- It is never used to recognise someone in another game.

**Each cue has to earn its place.** They are tried one at a time against the lists of who is who, and only those that lower the errors stay. When it still isn't clear, the doubt goes to a person, as today.

**Face recognition, and anything else that identifies a person by their body, stay forbidden.**

## Consequences

### Positive
- Players of one team can be told apart by more than where they are.
- A profile from many frames is steadier than one look, and later stages don't need the video.

### Negative
- Only two short clips have a list of who is who, so the first test is a sign, not a proof.
- Skin is a few pixels, and shade and blur change its colour. Height misleads when someone bends or is half hidden.
- The temporary profile needs a place of its own and a sure way to be deleted, also when a run stops halfway. Running the game again after that means measuring again.

### Neutral
- DP-01, the legal basis for pilots, has to cover this use.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Every cue at once, with equal weight | A weak cue, such as skin colour in the shade, could outvote a strong one. |
| Clothes only | Players may wear the same, and then nothing is left to compare. |
| Keep skin colour and height after the game | Not needed once the doubts are settled, and data about racial origin is sensitive under the LGPD. |
