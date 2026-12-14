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


def measure_loudness(video_path: str, *, target_lufs: float = -14.0,
                     true_peak_dbtp: float = -1.0, loudness_range_lu: float = 11.0) -> dict:
    """Measure integrated loudness and true peak without writing a new file."""
    src = ensure_readable_media(video_path)
    proc = run(
        ["-i", str(src), "-af", f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={loudness_range_lu}:print_format=json",
         "-f", "null", "-"],
        ffmpeg=find_ffmpeg(), check=False, timeout=900,
    )
    import json
    import re
    match = re.search(r"\{\s*\"input_i\".*?\}", proc.stderr or "", re.S)
    if not match:
        return {"available": False, "error": "FFmpeg loudnorm measurement output was unavailable"}
    try:
        raw = json.loads(match.group(0))
        def number(value):
            try:
                val = float(value)
                return val if math.isfinite(val) else None
            except (TypeError, ValueError):
                return None
        return {
            "available": True,
            "integrated_lufs": number(raw.get("input_i")),
            "true_peak_dbtp": number(raw.get("input_tp")),
            "loudness_range_lu": number(raw.get("input_lra")),
            "threshold_dbfs": number(raw.get("input_thresh")),
            "raw": raw,
        }
    except (json.JSONDecodeError, TypeError):
        return {"available": False, "error": "Could not parse FFmpeg loudnorm measurement"}


def normalize_audio_with_report(
    video_in: str,
    video_out: str,
    *,
    target_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    loudness_range_lu: float = 11.0,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
    tolerance_lu: float = 1.0,
) -> tuple[Path, dict]:
    """Two-pass EBU R128 normalize audio and remeasure the encoded output.

    FFmpeg uses measured input values for its linear second pass when possible,
    otherwise its loudnorm filter safely falls back to dynamic normalization.
    The source video is never modified.
    """
    src = ensure_readable_media(video_in)
    from ..video.probe import probe
    info = probe(str(src))
    if not info.has_audio:
        raise MediaError("Cannot normalize a video without an audio stream")
    try:
        target_lufs = float(target_lufs)
        true_peak_dbtp = float(true_peak_dbtp)
        loudness_range_lu = float(loudness_range_lu)
        tolerance_lu = float(tolerance_lu)
        crf = int(crf)
    except (TypeError, ValueError) as exc:
        raise MediaError("Loudness targets and encoding settings must be numeric") from exc
    if not all(map(math.isfinite, (target_lufs, true_peak_dbtp, loudness_range_lu, tolerance_lu))):
        raise MediaError("Loudness targets must be finite")
    if not -36 <= target_lufs <= -5 or not -9 <= true_peak_dbtp <= 0 or loudness_range_lu <= 0:
        raise MediaError("Require target LUFS -36..-5, true peak -9..0 dBTP, and positive LRA")
    if not 0 <= crf <= 51 or tolerance_lu < 0:
        raise MediaError("CRF must be 0..51 and tolerance non-negative")

    out = Path(video_out).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    before = measure_loudness(str(src), target_lufs=target_lufs,
                              true_peak_dbtp=true_peak_dbtp,
                              loudness_range_lu=loudness_range_lu)
    if not before.get("available"):
        raise MediaError(f"Input loudness measurement failed: {before.get('error')}")

    # These measured values drive FFmpeg's linear two-pass mode. FFmpeg may
    # internally select dynamic mode when linear gain would exceed the peak cap.
    raw = before.get("raw", {})
    fields = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    measured = [raw.get(key) for key in fields]
    use_two_pass = all(v is not None for v in measured)
    af = f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={loudness_range_lu}"
    if use_two_pass:
        af += ":measured_I={}:measured_TP={}:measured_LRA={}:measured_thresh={}:offset={}".format(*measured)
    af += ":linear=true:print_format=summary"

    exe = find_ffmpeg()
    run(
        ["-i", str(src), "-af", af, "-c:v", video_codec,
         "-preset", preset, "-crf", str(crf), "-c:a", "aac",
         "-movflags", "+faststart", str(out)],
        ffmpeg=exe, timeout=1800,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Audio normalization failed: {out}")
    after = measure_loudness(str(out))
    lufs = after.get("integrated_lufs")
    peak = after.get("true_peak_dbtp")
    meets = bool(after.get("available") and lufs is not None and peak is not None
                 and abs(lufs - target_lufs) <= tolerance_lu
                 and peak <= true_peak_dbtp + 0.2)
    report = {
        "normalization_applied": True,
        "method": "FFmpeg EBU R128 loudnorm; measured input, normalized output remeasured",
        "target_integrated_lufs": target_lufs,
        "target_true_peak_dbtp": true_peak_dbtp,
        "tolerance_lu": tolerance_lu,
        "input": {k: before.get(k) for k in ("integrated_lufs", "true_peak_dbtp", "loudness_range_lu")},
        "output": {k: after.get(k) for k in ("integrated_lufs", "true_peak_dbtp", "loudness_range_lu")},
        "meets_target": meets,
        "output_measurement_available": bool(after.get("available")),
    }
    if not after.get("available"):
        report["warning"] = after.get("error")
    elif not meets:
        report["warning"] = "Encoded output did not meet both loudness and true-peak targets; review report and listen before publishing."
    logger.info("Normalized audio %s: target=%s LUFS/%s dBTP, meets=%s", out.name, target_lufs, true_peak_dbtp, meets)
    return out, report


def normalize_audio(
    video_in: str,
    video_out: str,
    *,
    target: float = -14.0,
    true_peak: float = -1.0,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
) -> Path:
    """Normalize to a configurable target and remeasure the encoded output."""
    path, _ = normalize_audio_with_report(
        video_in, video_out, target_lufs=target, true_peak_dbtp=true_peak,
        crf=crf, preset=preset, video_codec=video_codec,
    )
    return path
