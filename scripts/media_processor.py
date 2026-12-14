"""FFmpeg media operations using only user-owned/licensed assets."""
from __future__ import annotations
import shutil
from pathlib import Path
from ytsc.video.convert import to_vertical
from ytsc.video.cut import cut_segment
from ytsc.audio.mixer import mix_music, normalize_audio
from ytsc.ffmpeg import ensure_readable_media, find_ffmpeg, run
from ytsc.video.probe import probe


def verticalize(source: str, output: str, width=1080, height=1920, layout="blur", fps=30) -> str:
    ensure_readable_media(source)
    return str(to_vertical(source, output, width=width, height=height, layout=layout, fps=fps))


def cut(source: str, output: str, start: float, end: float) -> str:
    ensure_readable_media(source)
    if start < 0 or end <= start:
        raise ValueError("Require 0 <= start < end")
    return str(cut_segment(source, output, start, end, reencode=True))


def mix_assets(video: str, narration: str | None, music: str | None, output: str, *, narration_volume=1.0, music_volume=0.15, music_license_confirmed=False) -> str:
    """Mix separate narration and optional music against the video duration.

    Background music is rejected unless the caller confirms ownership/license.
    Existing source audio is used only when no external narration is supplied.
    """
    ensure_readable_media(video)
    if narration:
        ensure_readable_media(narration)
    if music:
        ensure_readable_media(music)
        if not music_license_confirmed:
            raise PermissionError("Confirm that the music is owned or licensed before mixing")
    for name, volume in (("narration", narration_volume), ("music", music_volume)):
        if not 0 <= float(volume) <= 5:
            raise ValueError(f"{name} volume must be between 0 and 5")
    info = probe(video)
    out = Path(output).expanduser()
    protected = {Path(video).expanduser().resolve()}
    if narration:
        protected.add(Path(narration).expanduser().resolve())
    if music:
        protected.add(Path(music).expanduser().resolve())
    if out.expanduser().resolve() in protected:
        raise ValueError("Output must not overwrite source video, narration or music")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not narration and not music:
        shutil.copy2(video, out); return str(out)

    audio_parts = []
    if narration:
        voice_label = "v"
        filters = [f"[1:a]volume={float(narration_volume):.3f}[{voice_label}]"]
        audio_parts.append(f"[{voice_label}]")
        music_index = 2
    else:
        if not info.has_audio:
            raise ValueError("Video has no audio; supply narration")
        filters = [f"[0:a]volume={float(narration_volume):.3f}[v]"]
        audio_parts.append("[v]")
        music_index = 1
    if music:
        duration = max(0.1, info.duration)
        fade_out = min(1.5, duration / 4)
        filters.append(
            f"[{music_index}:a]volume={float(music_volume):.3f},"
            f"afade=t=in:st=0:d=0.4,"
            f"afade=t=out:st={max(0,duration-fade_out):.3f}:d={fade_out:.3f}[m]"
        )
        audio_parts.append("[m]")
    filters.append("".join(audio_parts) + f"amix=inputs={len(audio_parts)}:duration=longest:dropout_transition=2[a]")
    # If video audio exists without separate narration, it is also mapped through
    # the graph above. Clamp output to the visual duration, retaining sync.
    input_args = ["-i", video]
    if narration: input_args += ["-i", narration]
    if music: input_args += ["-stream_loop", "-1", "-i", music]
    run(input_args + ["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[a]",
                      "-t", f"{info.duration:.3f}", "-c:v", "copy", "-c:a", "aac",
                      "-movflags", "+faststart", str(out)], ffmpeg=find_ffmpeg(), timeout=1200)
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("Audio mix produced no output")
    return str(out)
