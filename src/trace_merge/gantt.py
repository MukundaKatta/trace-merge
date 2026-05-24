"""ASCII gantt chart of lanes over wall-clock time."""

from __future__ import annotations

from .merge import MergedTrace
from .summary import lane_summary


def render_gantt(
    merged: MergedTrace,
    width: int = 60,
    label_width: int | None = None,
) -> str:
    """Render an ASCII gantt chart of lane activity over wall-clock time.

    Each lane gets one row spanning from its first event to its last event,
    drawn proportionally inside the `width` characters of the chart. A trailing
    `>` marks the lane's last event.

    Args:
        merged: a MergedTrace from merge_traces().
        width: chart width in characters (default 60). Includes the leading
            and trailing `|` axis bars.
        label_width: how many chars to pad lane labels to. If None, the longest
            lane name wins.

    Returns:
        Multi-line string. Always non-empty; if there is only one event total,
        every lane row shows a single `=` at t=0.
    """
    stats = lane_summary(merged)
    if not stats:
        return "(no lanes with events)"

    # The chart's time origin is the earliest event across all lanes.
    # Using merged.events[0]/[-1] would be wrong if a lane has only one event
    # at the very start: lane_summary covers that correctly via min/max.
    global_first = min(s.first_ts for s in stats.values())
    global_last = max(s.last_ts for s in stats.values())
    total_span = global_last - global_first

    if label_width is None:
        label_width = max(len(name) for name in stats)
    # The inner drawable region sits between two `|` axis bars.
    inner = max(width - 2, 1)

    lines: list[str] = []
    for name in merged.lanes:
        s = stats.get(name)
        if s is None:
            # Lane was declared but had no events. Draw an empty bar so the
            # caller can see "this lane was registered but silent".
            lines.append(f"{name.ljust(label_width)}  |{' ' * inner}|")
            continue

        if total_span <= 0:
            # All events happened in the same instant. One `=` at the start,
            # rest of the bar blank.
            bar = "=" + " " * (inner - 1) if inner > 1 else "="
        else:
            start_off = s.first_ts - global_first
            end_off = s.last_ts - global_first
            start_col = int(round(start_off / total_span * (inner - 1)))
            end_col = int(round(end_off / total_span * (inner - 1)))
            # Make sure single-event lanes still show a visible mark.
            if end_col < start_col:
                end_col = start_col
            bar_chars: list[str] = [" "] * inner
            for c in range(start_col, end_col + 1):
                bar_chars[c] = "="
            # Trailing arrow head sits on the last column the lane reached,
            # overwriting the `=` so the eye finds the lane endpoint.
            bar_chars[end_col] = ">"
            bar = "".join(bar_chars)

        lines.append(f"{name.ljust(label_width)}  |{bar}|")

    # Time axis footer.
    axis_label = f"t=0{' ' * max(inner - 8, 1)}t={total_span:.1f}s"
    lines.append(f"{' ' * label_width}   {axis_label}")
    lines.append("")

    # Summary footer.
    event_bits = ", ".join(f"{name}={s.events}" for name, s in stats.items())
    lines.append(f"events: {event_bits}")
    lines.append(f"total wall clock: {total_span:.1f}s")

    return "\n".join(lines)
