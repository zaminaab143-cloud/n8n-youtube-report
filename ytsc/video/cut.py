"""Cutting clips out of a source video with FFmpeg."""

from __future__ import annotations

from pathlib import Path

from ..errors import MediaError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, run
from ..logging_setup import get_logger
from ..utils.time import clamp

logger = get_logger(__name__)


def cut_segment(
    input_path: str,
    output_path: str,
    start: float,
    end: float,
    *,
    reencode: bool = False,
    video_codec: str = "libx264",
    audio_codec: str = "aac",
    preset: str = "medium",
    crf: int = 23,
) -> Path:
    """Cut ``[start, end]`` seconds from *input_path* into *output_path*.

    By default the segment is copied (fast, stream-aligned). Set
    ``reencode=True`` for frame-accurate cuts (re-encodes video/audio).
    """
    src = ensure_readable_media(input_path)
    import math
    start, end = float(start), float(end)
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
        raise MediaError("Invalid cut range: require 0 <= start < end")
    start = clamp(start, 0.0, 1e9)
    end = clamp(end, start + 0.1, 1e9)
    out = Path(output_path).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    exe = find_ffmpeg()
    if reencode:
        args = [
            "-ss", f"{start:.3f}", "-i", str(src),
            "-t", f"{end - start:.3f}",
            "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
            "-c:a", audio_codec,
            "-movflags", "+faststart",
            str(out),
        ]
    else:
        # Stream copy is keyframe-limited. Seek after input for a closer
        # requested interval, then reset timestamps for clean MP4 duration.
        args = [
            "-i", str(src), "-ss", f"{start:.3f}",
            "-t", f"{end - start:.3f}",
            "-c", "copy", "-reset_timestamps", "1",
            str(out),
        ]

    run(args, ffmpeg=exe, timeout=900)
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Cut failed: output not produced at {out}")
    logger.info("Cut segment %s -> %s (%.1fs)", src.name, out.name, end - start)
    return out
