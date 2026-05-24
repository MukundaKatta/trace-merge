"""CLI: python -m trace_merge file1.jsonl file2.jsonl ... [> merged.jsonl]

Default output is the merged JSONL stream on stdout. Pass --gantt to render an
ASCII gantt chart instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .gantt import render_gantt
from .merge import TraceMergeError, merge_traces


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="trace-merge",
        description=(
            "Merge N agent JSONL audit logs into one chronological stream. "
            "Each event in the output carries a `lane` field set to the source file's "
            "stem (or a name passed via --lane-name)."
        ),
    )
    p.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="JSONL files to merge (in declared order; the order is used as the tie-breaker for identical timestamps)",
    )
    p.add_argument(
        "--lane-name",
        action="append",
        default=None,
        help="Override lane name for a file. Pass once per file in the same order as positional paths.",
    )
    p.add_argument(
        "--ts-key",
        default=None,
        help="Explicit timestamp key. Default: auto-detect ts/timestamp/time on the first event per file.",
    )
    p.add_argument(
        "--gantt",
        action="store_true",
        help="Render an ASCII gantt chart to stdout instead of the merged JSONL.",
    )
    p.add_argument(
        "--gantt-width",
        type=int,
        default=60,
        help="Width of the gantt chart in characters (default: 60). Ignored without --gantt.",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Write merged JSONL to this file instead of stdout (ignored with --gantt).",
    )
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        merged = merge_traces(
            paths=args.paths,
            lane_names=args.lane_name,
            ts_key=args.ts_key,
        )
    except TraceMergeError as e:
        # Surface user-facing errors on stderr with a clean prefix; the CLI is
        # the only place we add the "trace-merge:" tag.
        print(f"trace-merge: {e}", file=sys.stderr)
        return 1

    if args.gantt:
        print(render_gantt(merged, width=args.gantt_width))
        return 0

    if args.output is not None:
        merged.write_jsonl(args.output)
        return 0

    # Default: stream JSONL to stdout. ensure_ascii=False to keep unicode
    # event payloads readable when the user pipes the output into less or a
    # text editor.
    for ev in merged.events:
        sys.stdout.write(json.dumps(ev, ensure_ascii=False))
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
