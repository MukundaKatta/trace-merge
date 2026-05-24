"""Core merge engine: read N JSONL files, normalize timestamps, sort, tag with lane."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence


# Order matters: when ts_key is auto-detected we try these in order on the first event.
_TS_KEY_CANDIDATES = ("ts", "timestamp", "time")


class TraceMergeError(Exception):
    """Base class for trace-merge errors. All raised errors inherit from this."""


@dataclass
class MergedTrace:
    """Output of a merge_traces call.

    Attributes:
        events: list of dicts sorted by normalized ts, each carrying a `lane` field.
        lanes: lane names in the order they were passed in (or auto-derived from filenames).
        span_seconds: wall clock from the first event ts to the last event ts. 0.0 if <=1 event.
    """

    events: list[dict[str, Any]]
    lanes: list[str] = field(default_factory=list)
    span_seconds: float = 0.0

    def write_jsonl(self, path: str | Path) -> None:
        """Write the merged events as JSONL (one object per line) to `path`.

        Parent dirs must already exist. Each event is serialized with json.dumps,
        ensure_ascii=False so unicode in event payloads round-trips cleanly.
        """
        p = Path(path)
        with p.open("w", encoding="utf-8") as f:
            for ev in self.events:
                f.write(json.dumps(ev, ensure_ascii=False))
                f.write("\n")


def _normalize_ts(raw: Any) -> float:
    """Convert a ts value of unknown shape into a float of seconds since epoch.

    Recognized shapes:
        - float / int seconds  (e.g. 1779638601.262)
        - int milliseconds     (e.g. 1779638601262 — heuristic: > 1e12)
        - ISO 8601 string      (e.g. "2026-05-24T10:00:00Z" or with offset)

    Raises TraceMergeError on anything else.
    """
    if isinstance(raw, bool):
        # bool is a subclass of int in Python; reject it explicitly so True/False
        # don't sneak past as 1.0 / 0.0.
        raise TraceMergeError(f"ts value is a bool, not a timestamp: {raw!r}")
    if isinstance(raw, (int, float)):
        v = float(raw)
        # Heuristic: anything past 1e12 is almost certainly milliseconds.
        # 1e12 seconds is the year 33658, and 1e12 ms is 2001-09-09, so the split
        # is unambiguous for any real audit log.
        if v > 1e12:
            return v / 1000.0
        return v
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            raise TraceMergeError("ts string is empty")
        # datetime.fromisoformat in 3.11+ handles trailing "Z"; for 3.10
        # we substitute "+00:00" manually so users on either runtime work.
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError as e:
            raise TraceMergeError(f"ts string is not ISO 8601: {raw!r}") from e
        # Naive datetimes are interpreted as UTC. Most audit logs we see are UTC
        # anyway, and forcing a tz keeps the float comparable across files.
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    raise TraceMergeError(
        f"ts value is not numeric or string: {type(raw).__name__}={raw!r}"
    )


def _detect_ts_key(event: dict[str, Any]) -> str | None:
    """Pick the first ts-style key found on this event. Returns None if none match."""
    for k in _TS_KEY_CANDIDATES:
        if k in event:
            return k
    return None


def _iter_jsonl(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield (line_number, event_dict) pairs from a JSONL file.

    Line numbers are 1-indexed for human-friendly error messages.
    Blank lines and lines with only whitespace are silently skipped, since
    most JSONL writers tolerate them and our users do not want to debug a
    rogue newline at the end of a file.
    """
    with path.open("r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise TraceMergeError(
                    f"{path}:{lineno}: invalid JSON: {e.msg}"
                ) from e
            if not isinstance(obj, dict):
                raise TraceMergeError(
                    f"{path}:{lineno}: expected JSON object, got {type(obj).__name__}"
                )
            yield lineno, obj


def _default_lane_name(path: Path) -> str:
    """Use the filename stem as the lane name. e.g. runs/worker1.jsonl -> worker1."""
    return path.stem


def merge_traces(
    paths: Sequence[str | Path],
    lane_names: Sequence[str] | None = None,
    ts_key: str | None = None,
) -> MergedTrace:
    """Read N JSONL audit logs and return a single chronological MergedTrace.

    Args:
        paths: ordered list of JSONL file paths. Each becomes one lane.
        lane_names: optional parallel list of lane names. If omitted, each lane
            takes the filename stem (e.g. supervisor.jsonl -> "supervisor").
            Must have the same length as `paths` when provided.
        ts_key: optional explicit timestamp key. If omitted, the key is detected
            on a per-file basis by trying "ts", "timestamp", "time" in order
            against the first event in each file. Mixed shapes across files are
            fine; trace-merge normalizes all of them to float seconds.

    Returns:
        MergedTrace with events sorted by ts ascending. Ties are broken by file
        order (the lane that came first in `paths` wins), preserving the
        intuition that "supervisor before worker" survives a tie.

    Raises:
        TraceMergeError: if a file is unreadable, has no events, an event is
            missing a timestamp, or a timestamp value has an unsupported shape.
    """
    if not paths:
        raise TraceMergeError("no paths provided")

    resolved = [Path(p) for p in paths]

    if lane_names is None:
        lanes = [_default_lane_name(p) for p in resolved]
    else:
        if len(lane_names) != len(resolved):
            raise TraceMergeError(
                f"lane_names length ({len(lane_names)}) != paths length ({len(resolved)})"
            )
        lanes = list(lane_names)

    # Lane names should be unique; otherwise downstream summary/gantt code can't
    # tell two lanes apart. If the user passed duplicates we treat that as a
    # bug rather than silently disambiguating, because the merged file would
    # carry ambiguous `lane` values too.
    if len(set(lanes)) != len(lanes):
        dupes = sorted({n for n in lanes if lanes.count(n) > 1})
        raise TraceMergeError(f"lane names must be unique; duplicates: {dupes}")

    # (ts, file_index, lane, event) — file_index acts as the stable tie-breaker.
    rows: list[tuple[float, int, str, dict[str, Any]]] = []

    for file_idx, (path, lane) in enumerate(zip(resolved, lanes)):
        if not path.exists():
            raise TraceMergeError(f"file does not exist: {path}")

        effective_ts_key = ts_key
        first = True

        for lineno, event in _iter_jsonl(path):
            if first and effective_ts_key is None:
                effective_ts_key = _detect_ts_key(event)
                if effective_ts_key is None:
                    raise TraceMergeError(
                        f"{path}:{lineno}: no ts field found "
                        f"(tried {', '.join(_TS_KEY_CANDIDATES)})"
                    )
                first = False
            elif first:
                first = False

            if effective_ts_key not in event:
                raise TraceMergeError(
                    f"{path}:{lineno}: missing ts key {effective_ts_key!r}"
                )

            try:
                ts = _normalize_ts(event[effective_ts_key])
            except TraceMergeError as e:
                raise TraceMergeError(f"{path}:{lineno}: {e}") from e

            # Tag with lane. Copy so we don't mutate caller data; mutation here
            # would be confusing for anyone reusing the parsed objects.
            tagged = dict(event)
            tagged["lane"] = lane
            rows.append((ts, file_idx, lane, tagged))

    if not rows:
        # Empty inputs are not technically an error but downstream rendering
        # (gantt, summary) divides by span/uses min/max, so callers expecting
        # at least one event get a clearer message.
        raise TraceMergeError("no events found across all files")

    # Stable sort on (ts, file_index). Python's sort is stable, but adding
    # file_idx to the key makes the tie behavior explicit and survives a
    # future sort algorithm change.
    rows.sort(key=lambda r: (r[0], r[1]))

    events = [r[3] for r in rows]
    span = rows[-1][0] - rows[0][0] if len(rows) > 1 else 0.0

    return MergedTrace(events=events, lanes=lanes, span_seconds=span)
