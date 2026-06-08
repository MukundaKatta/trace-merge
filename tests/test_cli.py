"""Tests for the python -m trace_merge command-line interface."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from trace_merge.__main__ import main


def _write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_cli_merges_to_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "kind": "a1"}])
    _write_jsonl(b, [{"ts": 2.0, "kind": "b1"}])

    rc = main([str(a), str(b)])
    assert rc == 0

    out_lines = capsys.readouterr().out.splitlines()
    parsed = [json.loads(line) for line in out_lines]
    assert [e["kind"] for e in parsed] == ["a1", "b1"]
    assert [e["lane"] for e in parsed] == ["a", "b"]


def test_cli_writes_output_file(tmp_path: Path) -> None:
    a = tmp_path / "a.jsonl"
    _write_jsonl(a, [{"ts": 1.0, "kind": "x"}])
    out = tmp_path / "merged.jsonl"

    rc = main([str(a), "-o", str(out)])
    assert rc == 0

    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["lane"] == "a"


def test_cli_gantt_renders_chart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    _write_jsonl(a, [{"ts": 0.0}])
    _write_jsonl(b, [{"ts": 5.0}])

    rc = main([str(a), str(b), "--gantt"])
    assert rc == 0

    out = capsys.readouterr().out
    assert "total wall clock: 5.0s" in out


def test_cli_lane_name_override(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = tmp_path / "rawfile.jsonl"
    _write_jsonl(a, [{"ts": 1.0}])

    rc = main([str(a), "--lane-name", "nice"])
    assert rc == 0
    parsed = json.loads(capsys.readouterr().out.splitlines()[0])
    assert parsed["lane"] == "nice"


def test_cli_reports_error_on_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main([str(tmp_path / "nope.jsonl")])
    assert rc == 1
    err = capsys.readouterr().err
    assert "trace-merge:" in err
    assert "does not exist" in err
