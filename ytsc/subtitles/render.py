"""Burn subtitles / captions into a video using FFmpeg + libass."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ..errors import SubtitleError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, has_lib, run
from ..logging_setup import get_logger
from ..transcription.base import Transcript
from .ass import build_ass

logger = get_logger(__name__)


def _escape_sub_path(path: str) -> str:
    """Escape a file path for ffmpeg's subtitles filter."""
    p = str(path).replace("\\", "\\\\").replace("'", "\\'")
    return f"filename='{p}'"


def burn_subtitles(
    video_in: str,
    subtitle_path: str,
    video_out: str,
    *,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
    audio_codec: str = "aac",
) -> Path:
    """Hard-burn an .srt or .ass subtitle file into *video_out*."""
    ensure_readable_media(video_in)
    sub = Path(subtitle_path).expanduser()
    if not sub.exists():
        raise SubtitleError(f"Subtitle file not found: {sub}")
    out = Path(video_out).expanduser()
    if out.resolve() == Path(video_in).expanduser().resolve():
        raise SubtitleError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    exe = find_ffmpeg()
    if not has_lib(exe, "libass"):
        raise SubtitleError(
            "This ffmpeg build lacks libass; cannot burn subtitles."
        )

    vf = f"subtitles={_escape_sub_path(str(sub))}"
    run(
        ["-i", str(video_in), "-vf", vf,
         "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
         "-pix_fmt", "yuv420p", "-c:a", audio_codec,
         "-movflags", "+faststart", str(out)],
        ffmpeg=exe,
        timeout=1200,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise SubtitleError(f"Subtitle rendering failed: {out}")
    logger.info("Burned subtitles from %s into %s", sub.name, out.name)
    return out


def render_transcript_captions(
    video_in: str,
    video_out: str,
    transcript: Transcript,
    style_name: str = "minimal",
    *,
    max_chars: int = 42,
    max_duration: float = 5.0,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
    audio_codec: str = "aac",
) -> Path:
    """Render styled, word-highlighted captions from a transcript."""
    with tempfile.NamedTemporaryFile(
        "w", suffix=".ass", delete=False, encoding="utf-8"
    ) as tf:
        tf.write(build_ass(transcript, style_name, max_chars=max_chars,
                          max_duration=max_duration))
        ass_path = tf.name
    try:
        return burn_subtitles(
            video_in, ass_path, video_out, crf=crf, preset=preset,
            video_codec=video_codec, audio_codec=audio_codec,
        )
    finally:
        Path(ass_path).unlink(missing_ok=True)
