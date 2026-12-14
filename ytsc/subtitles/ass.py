"""Build ASS subtitle files with styled, word-highlighted captions."""

from __future__ import annotations

from typing import Optional

from ..transcription.base import Transcript, Word
from ..utils.time import seconds_to_ass_time
from .srt import SubtitleCue
from .styles import CaptionStyle, get_style

_PLAYRES_X = 1080
_PLAYRES_Y = 1920


def _wrap_highlights(words: list[Word], style: CaptionStyle) -> str:
    """Join words into one ASS line, wrapping highlighted words with tags."""
    parts: list[str] = []
    for w in words:
        token = w.text
        if w.highlight:
            parts.append(f"{style.highlight_tag()}{token}{style.reset_tag()}")
        else:
            parts.append(token)
    text = " ".join(parts)
    # ASS uses '\N' for manual line breaks; collapse any stray newlines.
    return text.replace("\n", " ").strip()


def _lines_from_transcript(
    transcript: Transcript,
    max_chars: int = 42,
    max_duration: float = 5.0,
):
    """Group transcript words into caption lines (preserving word objects)."""
    lines: list[tuple[float, float, list[Word]]] = []
    buf: list[Word] = []
    start: Optional[float] = None
    end = 0.0

    def flush():
        nonlocal buf, start, end
        if buf:
            lines.append((start or 0.0, end, list(buf)))
            buf.clear()

    for seg in transcript.segments:
        words = seg.words or [
            Word(text=t, start=seg.start, end=seg.end) for t in seg.text.split()
        ]
        for w in words:
            if start is None:
                start = w.start
            end = w.end
            buf.append(w)
            text = " ".join(x.text for x in buf)
            dur = end - (start or 0.0)
            if text.rstrip().endswith((".", "!", "?", ",")) and (
                len(text) >= max_chars or dur >= max_duration
            ):
                flush()
            elif len(text) >= max_chars:
                flush()
    flush()
    return lines


def _ass_events(lines, style: CaptionStyle) -> str:
    out = ["[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for start, end, words in lines:
        text = _wrap_highlights(words, style)
        out.append(
            f"Dialogue: 0,{seconds_to_ass_time(start)},"
            f"{seconds_to_ass_time(end)},Default,,0,0,0,,{text}"
        )
    return "\n".join(out)


def build_ass(
    transcript: Transcript,
    style_name: str = "minimal",
    *,
    max_chars: int = 42,
    max_duration: float = 5.0,
    resolution: tuple[int, int] = (_PLAYRES_X, _PLAYRES_Y),
) -> str:
    """Build a full ASS subtitle file string from a transcript."""
    style = get_style(style_name)
    lines = _lines_from_transcript(transcript, max_chars, max_duration)
    return _ass_document(style, resolution, _ass_events(lines, style))


def build_ass_from_cues(
    cues: list[SubtitleCue],
    style_name: str = "minimal",
    resolution: tuple[int, int] = (_PLAYRES_X, _PLAYRES_Y),
) -> str:
    """Build an ASS file from pre-made SRT cues (no per-word highlight)."""
    style = get_style(style_name)
    events = ["[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for cue in cues:
        text = cue.text.replace("\n", " ").strip()
        events.append(
            f"Dialogue: 0,{seconds_to_ass_time(cue.start)},"
            f"{seconds_to_ass_time(cue.end)},Default,,0,0,0,,{text}"
        )
    return _ass_document(style, resolution, "\n".join(events))


def _ass_document(style: CaptionStyle, resolution, events: str) -> str:
    rx, ry = resolution
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {rx}\n"
        f"PlayResY: {ry}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"{style.to_ass_style_block()}\n"
    )
    return header + "\n" + events + "\n"
