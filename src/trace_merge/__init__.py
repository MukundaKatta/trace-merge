"""trace-merge: stitch multiple agent JSONL audit logs into one chronological stream.

Public API:
    merge_traces(paths, lane_names=None, ts_key=None) -> MergedTrace
    MergedTrace                 — dataclass holding events, lanes, span_seconds, write_jsonl()
    lane_summary(merged)        — per-lane event counts and time bounds
    LaneStats                   — dataclass holding events, first_ts, last_ts
    render_gantt(merged, ...)   — render an ASCII gantt chart of lanes
    TraceMergeError             — base error class for all merge failures
"""

from .merge import (
    MergedTrace,
    TraceMergeError,
    merge_traces,
)
from .summary import LaneStats, lane_summary
from .gantt import render_gantt

__all__ = [
    "MergedTrace",
    "TraceMergeError",
    "merge_traces",
    "LaneStats",
    "lane_summary",
    "render_gantt",
]

__version__ = "0.1.0"
