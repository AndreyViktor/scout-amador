"""Moments a person should check: weak events, broken tracks, and stretches without the ball.

The rows are in order of how many known events the answer could change, and `why` says so (ADR-021).
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

import polars as pl

from scout_amador.core.config import ReviewConfig
from scout_amador.core.schemas import table
from scout_amador.core.types import UNCERTAIN, State

#: Why linking didn't join two tracks, for each reason in the link_doubts table.
LINK_DOUBTS = {
    "tie": "another track fits about as well",
    "no_colour": "one of them has no shirt colour to compare",
    "teams": "joining them would put two teams in one player",
    "cut": "joining them would put both sides of a cut in one player",
}


#: Between doubts that could change as many events, which kind comes first. Play may be missing in a ball gap.
KIND_ORDER = ("event", "ball_gap", "id_switch", "short_track")


@dataclass(frozen=True)
class Stakes:
    """What the known events say about each player, to count what an answer could change."""

    #: The player of each tracklet.
    player_of: Mapping[int, int]
    #: How many tracklets each player has.
    pieces: Counter[int]
    #: How many events each player is in.
    known: Counter[int]
    #: How many unreviewed events don't know the team of each player.
    waiting: Counter[int]

    @classmethod
    def of(cls, events: pl.DataFrame, players: pl.DataFrame) -> "Stakes":
        known, waiting = Counter(), Counter()
        for e in events.iter_rows(named=True):
            sides = [(e["from_player"], e["from_team"]), (e["to_player"], e["to_team"])]
            known.update({p for p, _ in sides})
            if e["state"] != State.REVIEWED:
                waiting.update({p for p, team in sides if team == UNCERTAIN})
        player_of = dict(players.select("tracklet_id", "player_id").iter_rows())
        return cls(player_of, Counter(player_of.values()), known, waiting)


def _item(
    kind: str, start: float, end: float, reason: str, tracklets: str, changes: int, because: str
) -> dict:
    """A row of the queue, and in `changes` how many known events its answer could change."""
    return {
        "time_s": start,
        "end_s": end,
        "kind": kind,
        "reason": reason,
        "tracklets": tracklets,
        "changes": changes,
        "why": f"{because}; lasts {end - start:.1f} s",
    }


def _events(n: int) -> str:
    return f"{n} event{'' if n == 1 else 's'}"


def _could_change(n: int) -> str:
    return f"{_events(n)} could change"


def weak_events(events: pl.DataFrame, stakes: Stakes) -> list[dict]:
    items = []
    for e in events.filter(pl.col("confidence") == "low").iter_rows(named=True):
        sides = [(e["from_player"], e["from_team"]), (e["to_player"], e["to_team"])]
        unknown = [p for p, team in sides if team == UNCERTAIN]
        if unknown:
            player = max(unknown, key=lambda p: stakes.waiting[p])
            changes = stakes.waiting[player]
            cause = f"the team of P{player} is unknown"
        else:
            changes, cause = 1, "this one"
        items.append(
            _item(
                "event",
                e["time_s"],
                e["time_s"] + e["gap_s"],
                f"{e['type']} with low confidence ({e['flags'] or 'weak evidence'})",
                f"P{e['from_player']}->P{e['to_player']}",
                changes,
                f"{_could_change(changes)}: {cause}",
            )
        )
    return items


def short_tracks(tracklets: pl.DataFrame, stakes: Stakes, c: ReviewConfig) -> list[dict]:
    times = (
        tracklets.group_by("tracklet_id")
        .agg(start=pl.col("time_s").min(), end=pl.col("time_s").max())
        .filter(pl.col("end") - pl.col("start") < c.short_track_s)
        .sort("start", "tracklet_id")
    )
    items = []
    for t, start, end in times.iter_rows():
        player = stakes.player_of[t]
        known = stakes.known[player]
        changes = 0
        if not known:
            because = f"no known event depends on it: P{player} has none"
        elif stakes.pieces[player] > 1:
            # Which of the player's tracks made each event isn't known here, so none is counted (ADR-021).
            because = (
                f"no known event is counted: linking already joined it to other tracks, as P{player}, "
                f"but {_events(known)} of P{player} may depend on it"
            )
        else:
            changes = known
            because = f"{_could_change(changes)}: P{player} is this track alone"
        reason = f"track #{t} is shorter than {c.short_track_s:g} s: noise, occlusion or broken identity"
        items.append(_item("short_track", start, end, reason, str(t), changes, because))
    return items


def unsure_links(doubts: pl.DataFrame, stakes: Stakes) -> list[dict]:
    """Pairs of tracks that may be one player, but that linking didn't join."""
    items = []
    for d in doubts.iter_rows(named=True):
        a, b = d["from_tracklet"], d["to_tracklet"]
        pair = stakes.player_of[a], stakes.player_of[b]
        fewer = min(pair, key=lambda p: stakes.known[p])
        other = pair[1] if fewer == pair[0] else pair[0]
        changes = stakes.known[fewer]
        if changes:
            because = f"{_could_change(changes)}: those of P{fewer}, if P{fewer} and P{other} are one player"
        else:
            because = f"no known event would move to another player: P{fewer} has none"
        reason = (
            f"track #{a} ended and #{b} started nearby: maybe the same player, but {LINK_DOUBTS[d['reason']]}"
        )
        items.append(_item("id_switch", d["start_s"], d["end_s"], reason, f"{a}->{b}", changes, because))
    return items


def ball_gaps(ball: pl.DataFrame, c: ReviewConfig) -> list[dict]:
    """Long stretches with no ball position. A chance can hide in one."""
    gaps = (
        ball.sort("frame")
        .with_columns(lost=pl.col("x").is_null())
        .with_columns(run=pl.col("lost").rle_id())
        .filter("lost")
        .group_by("run", maintain_order=True)
        .agg(start=pl.col("time_s").first(), end=pl.col("time_s").last())
        .filter(pl.col("end") - pl.col("start") >= c.ball_gap_s)
    )
    because = "no known event would change, but play may be missing here"
    return [
        _item("ball_gap", s, e, f"ball not seen for {e - s:.1f} s", "", 0, because)
        for s, e in gaps.select("start", "end").iter_rows()
    ]


def _rank(item: dict) -> tuple:
    """Most events first, then by kind, then the longer one as `why` shows it, then the earlier one."""
    length = round(item["end_s"] - item["time_s"], 1)
    return -item["changes"], KIND_ORDER.index(item["kind"]), -length, item["time_s"]


def review_queue(
    events: pl.DataFrame,
    tracklets: pl.DataFrame,
    players: pl.DataFrame,
    doubts: pl.DataFrame,
    ball: pl.DataFrame,
    c: ReviewConfig,
) -> pl.DataFrame:
    """Every doubt, the one that matters most first. `players` is the tracklet_players table."""
    stakes = Stakes.of(events, players)
    items = (
        weak_events(events, stakes)
        + short_tracks(tracklets, stakes, c)
        + unsure_links(doubts, stakes)
        + ball_gaps(ball, c)
    )
    rows = [{k: v for k, v in i.items() if k != "changes"} for i in sorted(items, key=_rank)]
    return table("review_queue", rows)
