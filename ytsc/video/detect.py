"""Potential-Shorts segment detection.

Uses FFmpeg scene-change detection and (optionally) silence detection to
propose candidate Shorts clips from a long-form video. All operations are
deterministic and run fully offline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from ..errors import MediaError
from ..ffmpeg import find_ffmpeg, run
from ..logging_setup import get_logger
from ..utils.time import clamp
from .probe import probe

logger = get_logger(__name__)

_PTS_RE = re.compile(r"pts_time:([\d.]+)")
_SILENCE_RE = re.compile(
    r"silence_(start|end):\s*([\d.]+)"
)


@dataclass
class Segment:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def as_dict(self) -> dict:
        return {"start": round(self.start, 3), "end": round(self.end, 3)}


def detect_scene_changes(path: str, threshold: float = 0.35) -> list[float]:
    """Return a sorted list of scene-change timestamps (seconds)."""
    exe = find_ffmpeg()
    proc = run(
        ["-i", str(path), "-vf", f"select='gt(scene,{threshold})',showinfo",
         "-f", "null", "-"],
        ffmpeg=exe,
        check=False,
        timeout=600,
    )
    times: list[float] = []
    for line in proc.stderr.splitlines():
        m = _PTS_RE.search(line)
        if m:
            times.append(float(m.group(1)))
    times = sorted(set(times))
    logger.info("Detected %d scene changes in %s", len(times), path)
    return times


def detect_silence(
    path: str, noise_db: float = -35.0, min_duration: float = 0.5
) -> list[tuple[float, float]]:
    """Return a list of (start, end) silence intervals in seconds."""
    exe = find_ffmpeg()
    proc = run(
        ["-i", str(path), "-af",
         f"silencedetect=noise={noise_db}dB:d={min_duration}", "-f", "null", "-"],
        ffmpeg=exe,
        check=False,
        timeout=600,
    )
    intervals: list[tuple[float, float]] = []
    start: Optional[float] = None
    for line in proc.stderr.splitlines():
        m = _SILENCE_RE.search(line)
        if not m:
            continue
        kind, val = m.group(1), float(m.group(2))
        if kind == "start":
            start = val
        elif kind == "end" and start is not None:
            intervals.append((start, val))
            start = None
    return intervals


def _build_segments(
    duration: float,
    changes: list[float],
    min_duration: float,
    max_duration: float,
    target: float,
) -> list[Segment]:
    """Greedily split *duration* at scene changes into Shorts-sized clips."""
    boundaries = sorted(set([0.0, *changes, duration]))
    segments: list[Segment] = []
    cursor = 0.0
    while cursor < duration - 0.1:
        # Find the next scene change that yields at least min_duration.
        next_cut = None
        for b in boundaries:
            if b > cursor + min_duration - 1e-6:
                next_cut = b
                break
        if next_cut is None or next_cut > cursor + max_duration:
            end = min(cursor + max_duration, duration)
        else:
            end = next_cut
        end = clamp(end, cursor + 1.0, duration)
        if end - cursor >= 1.0:
            segments.append(Segment(start=cursor, end=end))
        cursor = end
    return segments


def detect_segments(
    path: str,
    min_duration: float = 20.0,
    max_duration: float = 60.0,
    target_duration: float = 45.0,
    scene_threshold: float = 0.35,
    use_silence: bool = True,
) -> list[Segment]:
    """Propose candidate Shorts segments from a long-form video.

    Combines scene-change detection with silence boundaries so clips tend
    to start/end on natural pauses.
    """
    info = probe(path)
    if info.duration <= 0:
        raise MediaError(f"Cannot determine duration of {path}")

    changes = detect_scene_changes(path, scene_threshold)

    if use_silence:
        silences = detect_silence(path)
        # Prefer silence boundaries near scene changes as cut points.
        for s_start, s_end in silences:
            mid = (s_start + s_end) / 2.0
            if s_end - s_start >= 0.4:
                changes.append(mid)
        changes = sorted(set(changes))

    segments = _build_segments(
        info.duration, changes, min_duration, max_duration, target_duration
    )
    logger.info("Proposed %d Shorts segments for %s", len(segments), path)
    return segments
