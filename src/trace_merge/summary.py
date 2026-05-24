"""Per-lane summary statistics: count, first ts, last ts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .merge import MergedTrace, _normalize_ts


@dataclass
class LaneStats:
    """Per-lane stats: event count and time bounds in float seconds since epoch."""

    events: int
    first_ts: float
    last_ts: float

    @property
    def span_seconds(self) -> float:
        """Wall-clock seconds covered by this lane. 0 for a single-event lane."""
        return self.last_ts - self.first_ts


def lane_summary(merged: MergedTrace) -> dict[str, LaneStats]:
    """Return per-lane stats keyed by lane name.

    Lanes are returned in the order they were declared on the MergedTrace, even
    if a particular lane has zero events (it is omitted in that case so
    downstream callers can rely on `stats.events >= 1`).
    """
    by_lane: dict[str, list[float]] = {name: [] for name in merged.lanes}

    for ev in merged.events:
        lane = ev.get("lane")
        if lane not in by_lane:
            continue
        # The merge step has already normalized into float seconds, but the
        # raw ts is still present on the event. Re-normalize via the same
        # helper so this module stays decoupled from the original key choice.
        ts_raw = _pick_ts(ev)
        if ts_raw is None:
            continue
        try:
            by_lane[lane].append(_normalize_ts(ts_raw))
        except Exception:
            # If somehow we cannot re-normalize, skip rather than crash the
            # summary. The merge step would have already raised on a real
            # bad timestamp, so this is defensive.
            continue

    out: dict[str, LaneStats] = {}
    for name in merged.lanes:
        ts_list = by_lane[name]
        if not ts_list:
            continue
        out[name] = LaneStats(
            events=len(ts_list),
            first_ts=min(ts_list),
            last_ts=max(ts_list),
        )
    return out


def _pick_ts(event: dict[str, Any]) -> Any | None:
    """Find the timestamp field on an event using the same candidate set as merge.

    Kept local rather than imported from merge.py so we can quietly handle the
    case where someone constructs a MergedTrace by hand with custom ts keys.
    """
    for k in ("ts", "timestamp", "time"):
        if k in event:
            return event[k]
    return None
