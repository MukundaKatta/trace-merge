"""Tiny demo: merge a supervisor + 2 worker JSONL logs and print the result.

Run from the repo root:
    python3 examples/orchestra_demo.py
"""

from __future__ import annotations

import json
from pathlib import Path

from trace_merge import lane_summary, merge_traces, render_gantt

HERE = Path(__file__).parent


def main() -> None:
    paths = [HERE / "sup.jsonl", HERE / "w1.jsonl", HERE / "w2.jsonl"]

    merged = merge_traces(paths)

    print("=== merged chronological stream ===")
    for ev in merged.events:
        # Print a compact one-line view per event.
        kind = ev.get("kind", "?")
        tool = ev.get("tool", "")
        msg = ev.get("msg", ev.get("error", ""))
        print(f"  t={ev['ts']:.3f}  [{ev['lane']:<10}]  {kind:<14}  {tool:<14}  {msg}")

    print()
    print("=== per-lane summary ===")
    for name, stats in lane_summary(merged).items():
        print(
            f"  {name:<12}  events={stats.events:<3}  "
            f"first={stats.first_ts:.3f}  last={stats.last_ts:.3f}  "
            f"span={stats.span_seconds:.3f}s"
        )

    print()
    print("=== ascii gantt ===")
    print(render_gantt(merged, width=60))

    print()
    print(f"total wall clock across lanes: {merged.span_seconds:.3f}s")
    print(f"total events: {len(merged.events)}")

    # Optional: dump to disk so you can pipe into trace-tree.
    out_path = HERE / "merged.jsonl"
    merged.write_jsonl(out_path)
    print(f"\nmerged stream written to {out_path}")


if __name__ == "__main__":
    main()
