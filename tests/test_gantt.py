"""Tests for the ASCII gantt renderer."""

from __future__ import annotations

import json
from pathlib import Path

from trace_merge import merge_traces, render_gantt


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_each_lane_gets_a_bar(tmp_path: Path) -> None:
    sup = tmp_path / "supervisor.jsonl"
    w1 = tmp_path / "worker1.jsonl"
    _write_jsonl(sup, [{"ts": 0.0}, {"ts": 1.0}])
    _write_jsonl(w1, [{"ts": 2.0}, {"ts": 5.0}])

    merged = merge_traces([sup, w1])
    chart = render_gantt(merged, width=40)
    lines = chart.splitlines()
    sup_line = next(line for line in lines if line.startswith("supervisor"))
    w1_line = next(line for line in lines if line.startswith("worker1"))
    assert "=" in sup_line and ">" in sup_line
    assert "=" in w1_line and ">" in w1_line


def test_bar_starts_at_lane_first_event_offset(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    # a runs from t=0 to t=2, b runs from t=8 to t=10. Total span = 10.
    _write_jsonl(a, [{"ts": 0.0}, {"ts": 2.0}])
    _write_jsonl(b, [{"ts": 8.0}, {"ts": 10.0}])

    merged = merge_traces([a, b])
    chart = render_gantt(merged, width=22)
    lines = chart.splitlines()
    a_line = next(line for line in lines if line.startswith("a"))
    b_line = next(line for line in lines if line.startswith("b"))

    # b's bar should appear to the right of a's. We compare the index of the
    # first `=` after the lane label/axis bar.
    def first_eq(line: str) -> int:
        bar_start = line.index("|") + 1
        return bar_start + line[bar_start:].index("=")

    assert first_eq(b_line) > first_eq(a_line)


def test_total_wall_clock_in_footer(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 0.0}])
    _write_jsonl(b, [{"ts": 5.2}])

    merged = merge_traces([a, b])
    chart = render_gantt(merged)
    assert "total wall clock: 5.2s" in chart


def test_event_counts_in_footer(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": i * 1.0} for i in range(4)])
    _write_jsonl(b, [{"ts": i * 0.5 + 0.1} for i in range(8)])

    merged = merge_traces([a, b])
    chart = render_gantt(merged)
    assert "a=4" in chart
    assert "b=8" in chart


def test_single_lane_renders_without_crashing(tmp_path: Path) -> None:
    a = tmp_path / "only.jsonl"
    _write_jsonl(a, [{"ts": 1.0}, {"ts": 2.0}])
    chart = render_gantt(merge_traces([a]))
    assert "only" in chart
    assert "total wall clock" in chart


def test_all_events_same_ts_does_not_divide_by_zero(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 100.0}])
    _write_jsonl(b, [{"ts": 100.0}])
    chart = render_gantt(merge_traces([a, b]))
    # Total span is 0.0, but the renderer must still emit visible bars.
    assert "=" in chart
    assert "total wall clock: 0.0s" in chart


def test_label_width_padding_aligns_bars(tmp_path: Path) -> None:
    short = tmp_path / "s.jsonl"
    long_name = tmp_path / "supervisor_alpha.jsonl"
    _write_jsonl(short, [{"ts": 0.0}, {"ts": 1.0}])
    _write_jsonl(long_name, [{"ts": 0.0}, {"ts": 1.0}])

    chart = render_gantt(merge_traces([short, long_name]))
    lines = chart.splitlines()
    s_line = next(line for line in lines if line.startswith("s "))
    long_line = next(line for line in lines if line.startswith("supervisor_alpha"))
    # Both should have their `|` axis bar in the same column.
    assert s_line.index("|") == long_line.index("|")
