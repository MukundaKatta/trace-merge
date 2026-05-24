"""Tests for the per-lane summary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from trace_merge import LaneStats, lane_summary, merge_traces


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_summary_counts_per_lane(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 1.0}, {"ts": 2.0}, {"ts": 3.0}])
    _write_jsonl(b, [{"ts": 1.5}])

    merged = merge_traces([a, b])
    stats = lane_summary(merged)

    assert stats["a"].events == 3
    assert stats["b"].events == 1


def test_summary_first_and_last_ts(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 10.0}, {"ts": 20.0}, {"ts": 30.0}])

    merged = merge_traces([a])
    stats = lane_summary(merged)

    assert stats["a"].first_ts == pytest.approx(10.0)
    assert stats["a"].last_ts == pytest.approx(30.0)
    assert stats["a"].span_seconds == pytest.approx(20.0)


def test_summary_returns_lane_stats_dataclass(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    stats = lane_summary(merge_traces([a]))
    assert isinstance(stats["a"], LaneStats)


def test_summary_preserves_lane_declaration_order(tmp_path: Path) -> None:
    a = tmp_path / "first.jsonl"
    b = tmp_path / "second.jsonl"
    c = tmp_path / "third.jsonl"
    _write_jsonl(a, [{"ts": 5.0}])
    _write_jsonl(b, [{"ts": 1.0}])
    _write_jsonl(c, [{"ts": 3.0}])

    merged = merge_traces([a, b, c])
    stats = lane_summary(merged)
    assert list(stats.keys()) == ["first", "second", "third"]


def test_summary_handles_iso_timestamps_in_events(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(
        a,
        [
            {"ts": "2026-05-24T10:00:00Z"},
            {"ts": "2026-05-24T10:00:10Z"},
        ],
    )
    stats = lane_summary(merge_traces([a]))
    assert stats["a"].events == 2
    assert stats["a"].span_seconds == pytest.approx(10.0)
