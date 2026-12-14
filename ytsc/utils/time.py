"""Time / timestamp helpers shared across modules."""

from __future__ import annotations

import re

# SRT timestamp format: HH:MM:SS,mmm
_SRT_TS = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")


def seconds_to_srt_time(seconds: float) -> str:
    """Format *seconds* as an SRT timestamp ``HH:MM:SS,mmm``."""
    if seconds < 0:
        seconds = 0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt_time_to_seconds(ts: str) -> float:
    """Parse an SRT or WebVTT timestamp into seconds."""
    ts = ts.strip().replace(".", ",")
    m = _SRT_TS.match(ts)
    if not m:
        raise ValueError(f"Invalid timestamp: {ts!r}")
    h, mm, ss, ms = m.groups()
    return int(h) * 3600 + int(mm) * 60 + int(ss) + int(ms.ljust(3, "0")) / 1000.0


def seconds_to_ass_time(seconds: float) -> str:
    """Format *seconds* as an ASS timestamp ``H:MM:SS.cc``."""
    if seconds < 0:
        seconds = 0
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 3600 * 100)
    m, cs = divmod(cs, 60 * 100)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def format_hms(seconds: float) -> str:
    """Human-friendly ``Hh Mm Ss`` style label."""
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    if h:
        return f"{h}h {m}m {s:04.1f}s"
    if m:
        return f"{m}m {s:04.1f}s"
    return f"{s:.1f}s"


def parse_timestamp(ts: str) -> float:
    """Parse ``HH:MM:SS``, ``MM:SS`` or plain seconds into seconds."""
    ts = ts.strip()
    if ":" not in ts:
        return float(ts)
    parts = ts.split(":")
    parts = [float(p) for p in parts]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    h, m, s = parts
    return h * 3600 + m * 60 + s


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
