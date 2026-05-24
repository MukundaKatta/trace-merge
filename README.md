# trace-merge

Merge N agent JSONL audit logs into one chronological stream, with a `lane` field per event so you can tell which agent did what at each moment.

Zero runtime dependencies. Python 3.10+. About 150 lines of stdlib.

## Install

```bash
pip install trace-merge
```

## Why

If you run more than one agent at a time (a supervisor plus workers, a fan-out reduce, an orchestra of specialists), each agent writes its own JSONL audit log. Reading them side by side in three terminal panes is painful. trace-merge reads all of them, sorts events by timestamp, tags each event with a lane, and gives you one file you can scroll through.

It is `tail -f` for many JSONL files, except the output is itself JSON-aware and queryable.

## Quickstart

```python
from trace_merge import merge_traces, lane_summary, render_gantt

merged = merge_traces(
    paths=["runs/supervisor.jsonl", "runs/worker1.jsonl", "runs/worker2.jsonl"],
)

print(f"{len(merged.events)} events across {len(merged.lanes)} lanes")
print(f"wall clock: {merged.span_seconds:.2f}s")

merged.write_jsonl("runs/all.jsonl")

for name, stats in lane_summary(merged).items():
    print(f"{name}: {stats.events} events, span {stats.span_seconds:.2f}s")

print(render_gantt(merged, width=60))
```

Lane names default to filename stems (`worker1.jsonl` becomes lane `worker1`), but you can pass `lane_names=[...]` explicitly when the filenames are not friendly.

## CLI

```bash
# Merge to stdout
python3 -m trace_merge sup.jsonl w1.jsonl w2.jsonl > merged.jsonl

# Or write directly to a file
python3 -m trace_merge -o merged.jsonl sup.jsonl w1.jsonl w2.jsonl

# Render an ASCII gantt chart instead
python3 -m trace_merge --gantt sup.jsonl w1.jsonl w2.jsonl
```

Sample gantt:

```
supervisor   |==>                                                       |
worker1      |   ==========>                                            |
worker2      |    =============================>                        |
              t=0                                                       t=5.2s

events: supervisor=4, worker1=4, worker2=5
total wall clock: 5.2s
```

## Timestamp shapes recognized

trace-merge normalizes every ts to float seconds internally so all your lanes line up regardless of how they wrote their logs:

| shape | example | how it's parsed |
|---|---|---|
| float seconds | `1779638601.262` | unchanged |
| int seconds | `1779638601` | cast to float |
| int milliseconds | `1779638601262` | divided by 1000 (heuristic: >1e12) |
| ISO 8601 string | `"2026-05-24T10:00:00Z"` | parsed to UTC float |

The timestamp key is auto-detected per file. trace-merge tries `ts`, `timestamp`, `time` in that order against the first event. You can pin it explicitly with `ts_key="when"` or `--ts-key when`.

## Recognized JSONL shapes

The merger reads any JSONL file where each line is a JSON object with one of the recognized timestamp keys. That covers:

- [`agenttrace`](https://github.com/MukundaKatta/agenttrace-foundry)
- [`agentleash`](https://github.com/MukundaKatta/agentleash)
- [`agentsnap`](https://github.com/MukundaKatta/AgentSnap) (treats top-level steps as events)
- `agent-step-log`
- any other JSONL with a `ts` / `timestamp` / `time` field

## Tie-breaking

If two events share an identical timestamp, the file order you passed to `merge_traces` wins. That means "supervisor before worker" survives a clock tie if you pass the supervisor file first.

## Composes with

- [`trace-tree`](https://github.com/MukundaKatta/trace-tree) — render the merged stream as a tree.
- [`tool-call-diff`](https://github.com/MukundaKatta/tool-call-diff) — compare a baseline merged stream against a candidate.
- [`agenttrace`](https://github.com/MukundaKatta/agenttrace-foundry), [`agentleash`](https://github.com/MukundaKatta/agentleash) — audit log producers.

## What it is not

- Not a tracing system. It does not own the write side.
- Not a log shipper. It does not send anything anywhere.
- Not a live tailer. It reads files start to finish, then exits.

It reads N JSONL files and writes one merged JSONL file. That is the whole library.

## Try it

```bash
git clone https://github.com/MukundaKatta/trace-merge
cd trace-merge
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest tests/ -v
.venv/bin/python examples/orchestra_demo.py
```

## License

MIT.
