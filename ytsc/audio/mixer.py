"""Audio mixing: background music under voice, volume control, normalization."""

from __future__ import annotations

import math
from pathlib import Path

from ..errors import MediaError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, run
from ..logging_setup import get_logger

logger = get_logger(__name__)


def mix_music(
    video_in: str,
    music_path: str,
    video_out: str,
    *,
    music_volume: float = 0.25,
    voice_volume: float = 1.0,
    fade_in: float = 1.0,
    fade_out: float = 1.0,
    loop_music: bool = True,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
) -> Path:
    """Mix *music_path* under the voice track of *video_in*.

    Only mixes when the user supplies properly-licensed / own music. The
    voice track is preserved at *voice_volume*; music sits at
    *music_volume* with gentle fades.
    """
    ensure_readable_media(video_in)
    music = ensure_readable_media(music_path)
    try:
        music_volume, voice_volume = float(music_volume), float(voice_volume)
        fade_in, fade_out = float(fade_in), float(fade_out)
    except (TypeError, ValueError) as exc:
        raise MediaError("Volumes and fades must be numeric") from exc
    if not all(map(math.isfinite, (music_volume, voice_volume, fade_in, fade_out))):
        raise MediaError("Volumes and fades must be finite")
    if not 0 <= music_volume <= 5 or not 0 <= voice_volume <= 5 or fade_in < 0 or fade_out < 0:
        raise MediaError("Volumes must be 0..5 and fades must be non-negative")
    out = Path(video_out).expanduser()
    if out.resolve() in {Path(video_in).expanduser().resolve(), music.resolve()}:
        raise MediaError("Refusing to overwrite source video or music")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    music_filter = "aresample=44100,"
    if loop_music:
        music_filter += "aloop=loop=-1:size=2e9,"
    music_filter += f"volume={music_volume},afade=t=in:st=0:d={fade_in}"

    # Determine duration from voice for the music fade-out.
    from ..video.probe import probe

    duration = probe(str(video_in)).duration
    music_filter += f",afade=t=out:st={max(0, duration - fade_out):.2f}:d={fade_out}"

    voice_filter = f"volume={voice_volume}"

    filter_complex = (
        f"[0:a]{voice_filter}[v];"
        f"[1:a]{music_filter}[m];"
        f"[v][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
    )

    exe = find_ffmpeg()
    run(
        ["-i", str(video_in), "-i", str(music),
         "-filter_complex", filter_complex,
         "-map", "0:v", "-map", "[a]",
         "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
         "-c:a", "aac", "-movflags", "+faststart", str(out)],
        ffmpeg=exe,
        timeout=1200,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Audio mix failed: {out}")
    logger.info("Mixed music %s under %s", music.name, video_in)
    return out


def normalize_audio(
    video_in: str,
    video_out: str,
    *,
    target: float = -16.0,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
) -> Path:
    """Loudness-normalize the audio track with a dynamic compressor."""
    src = ensure_readable_media(video_in)
    try:
        target, crf = float(target), int(crf)
    except (TypeError, ValueError) as exc:
        raise MediaError("Target loudness and CRF must be numeric") from exc
    if not math.isfinite(target) or not -36 <= target <= -5 or not 0 <= crf <= 51:
        raise MediaError("Target LUFS must be -36..-5 and CRF 0..51")
    out = Path(video_out).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    exe = find_ffmpeg()
    af = f"loudnorm=I={target}:TP=-1.5:LRA=11"
    run(
        ["-i", str(src), "-af", af,
         "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
         "-c:a", "aac", "-movflags", "+faststart", str(out)],
        ffmpeg=exe,
        timeout=1200,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Audio normalization failed: {out}")
    return out
