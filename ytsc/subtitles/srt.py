"""SRT subtitle parsing and generation (editable cue-level captions)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..transcription.base import Segment, Transcript, Word
from ..utils.time import seconds_to_srt_time, srt_time_to_seconds

_CUE_RE = re.compile(
    r"(\d+)\s*\n(\d{1,2}:\d{2}:\d{2}[,.]\d{1,3})\s*-->\s*"
    r"(\d{1,2}:\d{2}:\d{2}[,.]\d{1,3})\s*\n(.*?)(?=\n\d+\s*\n|\Z)",
    re.DOTALL,
)


@dataclass
class SubtitleCue:
    index: int
    start: float
    end: float
    text: str

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
        }


def parse_srt(content: str) -> list[SubtitleCue]:
    """Parse SRT text into a list of :class:`SubtitleCue`."""
    cues: list[SubtitleCue] = []
    for m in _CUE_RE.finditer(content.strip() + "\n"):
        idx = int(m.group(1))
        start = srt_time_to_seconds(m.group(2))
        end = srt_time_to_seconds(m.group(3))
        text = m.group(4).strip()
        cues.append(SubtitleCue(index=idx, start=start, end=end, text=text))
    return cues


def write_srt(cues: list[SubtitleCue]) -> str:
    """Serialize cues to SRT text."""
    parts: list[str] = []
    for cue in cues:
        parts.append(
            f"{cue.index}\n"
            f"{seconds_to_srt_time(cue.start)} --> {seconds_to_srt_time(cue.end)}\n"
            f"{cue.text.strip()}\n"
        )
    return "\n".join(parts).rstrip() + "\n"


def transcript_to_srt(
    transcript: Transcript,
    max_chars: int = 42,
    max_duration: float = 5.0,
) -> list[SubtitleCue]:
    """Group a transcript into readable, editable SRT cues.

    Splits on sentence boundaries and caps cue length / duration for
    comfortable on-screen reading.
    """
    cues: list[SubtitleCue] = []
    idx = 1
    buffer: list[str] = []
    buf_start: float | None = None
    buf_end = 0.0

    def flush() -> None:
        nonlocal buffer, buf_start, buf_end, idx
        if buffer:
            cues.append(
                SubtitleCue(
                    index=idx,
                    start=buf_start or 0.0,
                    end=buf_end,
                    text=" ".join(buffer),
                )
            )
            idx += 1
            buffer = []
            buf_start = None

    for seg in transcript.segments:
        if seg.words:
            tokens = seg.words
        else:
            # No word timestamps: spread segment text evenly across its span.
            raw = seg.text.split()
            n = max(1, len(raw))
            tokens = []
            span = seg.end - seg.start
            for i, w in enumerate(raw):
                t0 = seg.start + span * i / n
                t1 = seg.start + span * (i + 1) / n
                tokens.append(Word(text=w, start=t0, end=t1))
        for w in tokens:
            if buf_start is None:
                buf_start = w.start
            buf_end = w.end
            buffer.append(w.text)
            text = " ".join(buffer)
            dur = buf_end - (buf_start or 0.0)
            if text.endswith((".", "!", "?", ",")) and (
                len(text) >= max_chars or dur >= max_duration
            ):
                flush()
            elif len(text) >= max_chars:
                flush()
    flush()
    return cues
