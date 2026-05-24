"""Tests for merge_traces and the timestamp normalizer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from trace_merge import MergedTrace, TraceMergeError, merge_traces


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_two_files_interleaved_timestamps_merge_chronologically(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "kind": "a1"}, {"ts": 3.0, "kind": "a2"}])
    _write_jsonl(b, [{"ts": 2.0, "kind": "b1"}, {"ts": 4.0, "kind": "b2"}])

    merged = merge_traces([a, b])

    assert [e["kind"] for e in merged.events] == ["a1", "b1", "a2", "b2"]
    assert [e["lane"] for e in merged.events] == ["a", "b", "a", "b"]
    assert merged.lanes == ["a", "b"]
    assert merged.span_seconds == pytest.approx(3.0)


def test_three_files_with_one_second_offsets_keep_order(tmp_path: Path) -> None:
    sup = tmp_path / "supervisor.jsonl"
    w1 = tmp_path / "worker1.jsonl"
    w2 = tmp_path / "worker2.jsonl"
    _write_jsonl(sup, [{"ts": 0.0, "kind": "spawn"}])
    _write_jsonl(w1, [{"ts": 1.0, "kind": "w1_start"}, {"ts": 4.0, "kind": "w1_done"}])
    _write_jsonl(w2, [{"ts": 2.0, "kind": "w2_start"}, {"ts": 5.0, "kind": "w2_done"}])

    merged = merge_traces([sup, w1, w2])
    kinds = [e["kind"] for e in merged.events]
    assert kinds == ["spawn", "w1_start", "w2_start", "w1_done", "w2_done"]
    assert merged.span_seconds == pytest.approx(5.0)


def test_ts_in_float_seconds_normalizes_unchanged(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 1779638601.262, "kind": "x"}])
    merged = merge_traces([a])
    assert merged.events[0]["ts"] == 1779638601.262


def test_ts_in_int_milliseconds_normalizes_to_seconds(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    # 1779638601262 ms == 1779638601.262 s
    _write_jsonl(a, [{"ts": 1779638601262, "kind": "ms"}])
    _write_jsonl(b, [{"ts": 1779638602.0, "kind": "sec"}])
    merged = merge_traces([a, b])
    # ms event must come before the float-seconds event one second later.
    assert [e["kind"] for e in merged.events] == ["ms", "sec"]
    assert merged.span_seconds == pytest.approx(0.738, abs=0.01)


def test_ts_in_iso_string_normalizes(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(
        a,
        [
            {"ts": "2026-05-24T10:00:00Z", "kind": "first"},
            {"ts": "2026-05-24T10:00:05+00:00", "kind": "second"},
        ],
    )
    merged = merge_traces([a])
    assert [e["kind"] for e in merged.events] == ["first", "second"]
    assert merged.span_seconds == pytest.approx(5.0)


def test_identical_ts_stable_sort_by_file_order(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    c = tmp_path / "c.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "kind": "a"}])
    _write_jsonl(b, [{"ts": 1.0, "kind": "b"}])
    _write_jsonl(c, [{"ts": 1.0, "kind": "c"}])

    merged = merge_traces([a, b, c])
    assert [e["kind"] for e in merged.events] == ["a", "b", "c"]

    # Reverse paths and confirm the order flips with file order, not lexically.
    merged2 = merge_traces([c, b, a])
    assert [e["kind"] for e in merged2.events] == ["c", "b", "a"]


def test_missing_ts_key_raises_clean_error_with_file_and_line(tmp_path: Path) -> None:
    a = tmp_path / "broken.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "kind": "ok"}, {"kind": "no_ts"}])
    with pytest.raises(TraceMergeError) as exc:
        merge_traces([a])
    msg = str(exc.value)
    assert "broken.jsonl" in msg
    assert ":2" in msg
    assert "ts" in msg


def test_no_ts_field_anywhere_in_file_raises(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"kind": "no_timestamps_here"}])
    with pytest.raises(TraceMergeError, match="no ts field found"):
        merge_traces([a])


def test_lane_field_added_to_every_event(tmp_path: Path) -> None:
    a = tmp_path / "x.jsonl"
    b = tmp_path / "y.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    _write_jsonl(b, [{"ts": 2.0}])

    merged = merge_traces([a, b], lane_names=["alpha", "beta"])
    assert merged.events[0]["lane"] == "alpha"
    assert merged.events[1]["lane"] == "beta"
    assert merged.lanes == ["alpha", "beta"]


def test_explicit_lane_names_override_filename_stems(tmp_path: Path) -> None:
    a = tmp_path / "rawfile1.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    merged = merge_traces([a], lane_names=["nice_label"])
    assert merged.events[0]["lane"] == "nice_label"


def test_default_lane_names_use_filename_stem(tmp_path: Path) -> None:
    a = tmp_path / "supervisor.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    merged = merge_traces([a])
    assert merged.events[0]["lane"] == "supervisor"


def test_lane_name_length_mismatch_raises(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    with pytest.raises(TraceMergeError, match="length"):
        merge_traces([a], lane_names=["one", "two"])


def test_duplicate_lane_names_raise(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    _write_jsonl(b, [{"ts": 2.0}])
    with pytest.raises(TraceMergeError, match="unique"):
        merge_traces([a, b], lane_names=["same", "same"])


def test_no_paths_raises() -> None:
    with pytest.raises(TraceMergeError, match="no paths"):
        merge_traces([])


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(TraceMergeError, match="does not exist"):
        merge_traces([tmp_path / "nope.jsonl"])


def test_invalid_json_line_raises_with_line_number(tmp_path: Path) -> None:
    a = tmp_path / "bad.jsonl"
    a.write_text('{"ts":1.0}\nnot json\n', encoding="utf-8")
    with pytest.raises(TraceMergeError) as exc:
        merge_traces([a])
    assert ":2" in str(exc.value)
    assert "invalid JSON" in str(exc.value)


def test_explicit_ts_key_used_when_provided(tmp_path: Path) -> None:
    a = tmp_path / "custom.jsonl"
    _write_jsonl(a, [{"when": 2.0, "kind": "x"}, {"when": 1.0, "kind": "y"}])
    merged = merge_traces([a], ts_key="when")
    assert [e["kind"] for e in merged.events] == ["y", "x"]


def test_write_jsonl_roundtrips(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "msg": "hi"}])
    _write_jsonl(b, [{"ts": 2.0, "msg": "there"}])

    merged = merge_traces([a, b])
    out = tmp_path / "merged.jsonl"
    merged.write_jsonl(out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    reparsed = [json.loads(line) for line in lines]
    assert reparsed[0]["lane"] == "a"
    assert reparsed[1]["lane"] == "b"


def test_normalize_ts_rejects_bool() -> None:
    """A bool ts value should fail rather than silently behave like 1.0/0.0."""
    from trace_merge.merge import _normalize_ts

    with pytest.raises(TraceMergeError):
        _normalize_ts(True)


def test_blank_lines_in_jsonl_are_skipped(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    a.write_text('{"ts":1.0}\n\n{"ts":2.0}\n', encoding="utf-8")
    merged = merge_traces([a])
    assert len(merged.events) == 2


def test_merged_trace_returns_correct_type(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])
    merged = merge_traces([a])
    assert isinstance(merged, MergedTrace)
    assert merged.span_seconds == 0.0  # single event
