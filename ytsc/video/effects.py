"""Transitions and effects applied via FFmpeg filters."""

from __future__ import annotations

from pathlib import Path

from ..errors import MediaError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, run
from ..logging_setup import get_logger

logger = get_logger(__name__)


def apply_fade(
    input_path: str,
    output_path: str,
    fade_in: float = 0.5,
    fade_out: float = 0.5,
    *,
    duration: float | None = None,
    video_codec: str = "libx264",
    audio_codec: str = "aac",
    crf: int = 23,
    preset: str = "medium",
) -> Path:
    """Add fade-in / fade-out to both video and audio.

    *duration* (seconds) is required for the audio fade-out position; if not
    provided it is probed.
    """
    from .probe import probe

    src = ensure_readable_media(input_path)
    out = Path(output_path).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    if duration is None:
        duration = probe(str(src)).duration

    vf = f"fade=t=in:st=0:d={fade_in:.2f},fade=t=out:st={max(0, duration - fade_out):.2f}:d={fade_out:.2f}"
    af = f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={max(0, duration - fade_out):.2f}:d={fade_out:.2f}"

    exe = find_ffmpeg()
    run(
        ["-i", str(src), "-vf", vf, "-af", af,
         "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
         "-c:a", audio_codec, str(out)],
        ffmpeg=exe,
        timeout=900,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Fade effect failed: {out}")
    return out


def apply_ken_burns(
    input_path: str,
    output_path: str,
    zoom: float = 1.08,
    *,
    duration: float | None = None,
    video_codec: str = "libx264",
    crf: int = 23,
    preset: str = "medium",
) -> Path:
    """Apply a slow zoom ("Ken Burns") effect to keep Shorts feeling alive."""
    from .probe import probe

    src = ensure_readable_media(input_path)
    out = Path(output_path).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    if duration is None:
        duration = probe(str(src)).duration

    # zoompan needs a fixed output size; we zoom the center slightly over time.
    vf = (
        f"zoompan=z='min({zoom},(1+(i/({duration}*25))*({zoom}-1)))':"
        f"d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:f=25"
    )
    exe = find_ffmpeg()
    run(
        ["-i", str(src), "-vf", vf, "-c:v", video_codec, "-preset", preset,
         "-crf", str(crf), "-c:a", "copy", str(out)],
        ffmpeg=exe,
        timeout=900,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Ken Burns effect failed: {out}")
    return out
