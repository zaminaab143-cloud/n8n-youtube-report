"""End-to-end Short production pipeline.

Given a source video and a time range, produce a captioned, vertical,
metadata-ready Short. Each stage is independent and can also be called on
its own by the CLI / web API.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .audio.mixer import mix_music, normalize_audio_with_report
from .errors import YtscError
from .ffmpeg import find_ffmpeg
from .logging_setup import get_logger
from .metadata.generator import generate_metadata
from .subtitles.ass import build_ass
from .subtitles.render import burn_subtitles
from .subtitles.srt import write_srt
from .subtitles.srt import transcript_to_srt
from .transcription.factory import get_transcriber
from .video.convert import to_vertical
from .video.cut import cut_segment
from .video.probe import probe

logger = get_logger(__name__)


@dataclass
class ShortConfig:
    layout: str = "blur"
    caption_style: str = "minimal"
    transcriber: Optional[str] = None
    whisper_model: Optional[str] = None
    transcription_language: Optional[str] = None
    fps: int = 30
    width: int = 1080
    height: int = 1920
    crf: int = 23
    preset: str = "medium"
    music_path: Optional[str] = None
    music_license_confirmed: bool = False
    music_volume: float = 0.25
    voice_volume: float = 1.0
    apply_fade: bool = True
    fade_in: float = 0.4
    fade_out: float = 0.4
    max_chars: int = 42
    max_duration: float = 5.0
    num_titles: int = 3
    keep_intermediates: bool = False
    normalize_audio: bool = True
    target_lufs: float = -14.0
    true_peak_dbtp: float = -1.0
    script: Optional[str] = None  # for mock transcription

    def as_dict(self) -> dict:
        return {
            "layout": self.layout, "caption_style": self.caption_style,
            "fps": self.fps, "width": self.width, "height": self.height,
            "crf": self.crf, "preset": self.preset,
            "music_path": self.music_path,
            "music_license_confirmed": self.music_license_confirmed,
            "music_volume": self.music_volume,
            "voice_volume": self.voice_volume, "apply_fade": self.apply_fade,
            "transcriber": self.transcriber, "whisper_model": self.whisper_model,
            "transcription_language": self.transcription_language,
            "script": self.script,
            "fade_in": self.fade_in, "fade_out": self.fade_out,
            "max_chars": self.max_chars, "max_duration": self.max_duration,
            "num_titles": self.num_titles,
            "normalize_audio": self.normalize_audio,
            "target_lufs": self.target_lufs,
            "true_peak_dbtp": self.true_peak_dbtp,
        }


@dataclass
class ShortResult:
    clip_path: Optional[Path]
    vertical_path: Optional[Path]
    captioned_path: Optional[Path]
    final_path: Path
    srt_path: Path
    ass_path: Path
    transcript_json: str
    metadata_json: str
    duration: float
    audio_report: dict = field(default_factory=dict)
    audio_report_path: Optional[Path] = None

    def as_dict(self) -> dict:
        return {
            "clip": str(self.clip_path) if self.clip_path else None,
            "vertical": str(self.vertical_path) if self.vertical_path else None,
            "captioned": str(self.captioned_path) if self.captioned_path else None,
            "final": str(self.final_path),
            "output": str(self.final_path), "video_path": str(self.final_path),
            "srt": str(self.srt_path), "ass": str(self.ass_path),
            "transcript": json.loads(self.transcript_json),
            "metadata": json.loads(self.metadata_json),
            "duration": round(self.duration, 3),
            "audio_report": self.audio_report,
            "quality_report": self.audio_report,
            "audio_report_path": str(self.audio_report_path) if self.audio_report_path else None,
        }


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def produce_short(
    input_path: str,
    start: float,
    end: float,
    config: Optional[ShortConfig] = None,
    workdir: Optional[str] = None,
    progress_cb=None,
) -> ShortResult:
    """Produce one Short from ``[start, end]`` of *input_path*.

    *workdir* holds intermediates + outputs. *progress_cb* (optional) is
    called with ``(stage_name, fraction_done)``.
    """
    config = config or ShortConfig()
    src = Path(input_path).expanduser()
    if not src.exists() or not src.is_file():
        raise YtscError(f"Input video not found: {src}")
    import math
    from .subtitles.styles import CAPTION_STYLES
    from .video.convert import VALID_LAYOUTS
    try:
        start, end = float(start), float(end)
    except (TypeError, ValueError) as exc:
        raise YtscError("Start/end must be numeric seconds") from exc
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
        raise YtscError("Require finite timestamps with 0 <= start < end")
    if config.layout not in VALID_LAYOUTS:
        raise YtscError(f"Unsupported layout: {config.layout}")
    if config.caption_style not in CAPTION_STYLES:
        raise YtscError(f"Unsupported caption style: {config.caption_style}")
    if config.width < 2 or config.height < 2 or config.width % 2 or config.height % 2:
        raise YtscError("Output width and height must be positive even integers")
    if not 1 <= config.fps <= 120 or not 0 <= config.crf <= 51:
        raise YtscError("fps must be 1..120 and CRF must be 0..51")
    if not 0 <= config.music_volume <= 5 or not 0 <= config.voice_volume <= 5:
        raise YtscError("Audio volumes must be between 0 and 5")
    if config.num_titles < 1 or config.num_titles > 10:
        raise YtscError("num_titles must be between 1 and 10")
    duration = probe(str(src)).duration
    if end > duration + 0.05:
        raise YtscError(f"End time {end} exceeds video duration {duration:.3f}s")
    work = Path(workdir or (src.parent / f".ytsc_{int(start*1000)}_{int(end*1000)}"))
    _ensure_dir(work)

    def progress(stage: str, frac: float) -> None:
        if progress_cb:
            progress_cb(stage, frac)

    # 1) Cut the segment.
    clip = work / "clip.mp4"
    cut_segment(str(src), str(clip), start, end, reencode=True,
               preset=config.preset, crf=config.crf)
    progress("cut", 0.15)

    # 2) Convert to vertical 9:16.
    vertical = work / "vertical.mp4"
    to_vertical(
        str(clip), str(vertical), width=config.width, height=config.height,
        fps=config.fps, layout=config.layout, crf=config.crf, preset=config.preset,
        fade=config.apply_fade, fade_in=config.fade_in, fade_out=config.fade_out,
    )
    progress("convert", 0.35)

    # 3) Transcribe.
    transcriber = get_transcriber(config.transcriber, model_size=config.whisper_model)
    language = config.transcription_language or "en"
    transcribe_language = (None if language == "auto" and config.transcriber in ("whisper", "faster-whisper", "stt")
                           else "en" if language == "auto" else language)
    transcript = transcriber.transcribe(
        str(clip), script=config.script, language=transcribe_language,
    )
    transcript_json = json.dumps(transcript.as_dict())
    progress("transcribe", 0.55)

    # 4) Build editable SRT + styled ASS.
    cues = transcript_to_srt(transcript, max_chars=config.max_chars,
                             max_duration=config.max_duration)
    srt_path = work / "captions.srt"
    srt_path.write_text(write_srt(cues), encoding="utf-8")
    ass_path = work / "captions.ass"
    ass_path.write_text(build_ass(transcript, config.caption_style,
                                 max_chars=config.max_chars,
                                 max_duration=config.max_duration), encoding="utf-8")
    progress("captions", 0.7)

    # 5) Burn captions into the vertical video.
    captioned = work / "captioned.mp4"
    burn_subtitles(
        str(vertical), str(ass_path), str(captioned), crf=config.crf,
        preset=config.preset,
    )
    progress("render", 0.85)

    # 6) Optional music mix; require affirmative rights confirmation.
    mixed = work / "final.mp4"
    final_path = captioned
    if config.music_path and not config.music_license_confirmed:
        raise YtscError("Music mixing blocked: confirm the track is owned or licensed")
    if config.music_path:
        music = Path(config.music_path).expanduser()
        if not music.exists():
            logger.warning("Music file missing, skipping mix: %s", music)
        else:
            mix_music(
                str(captioned), str(music), str(mixed),
                music_volume=config.music_volume, voice_volume=config.voice_volume,
                fade_in=config.fade_in, fade_out=config.fade_out,
                preset=config.preset, crf=config.crf,
            )
            final_path = mixed
    progress("music", 0.92)

    # 7) Normalize the actual final render and remeasure its encoded audio.
    audio_report = {"normalization_applied": False, "reason": "disabled_by_config"}
    pre_normalized = final_path
    if config.normalize_audio:
        normalized = work / "normalized.mp4"
        final_path, audio_report = normalize_audio_with_report(
            str(pre_normalized), str(normalized),
            target_lufs=config.target_lufs,
            true_peak_dbtp=config.true_peak_dbtp,
            crf=config.crf, preset=config.preset,
        )
    progress("audio_normalize", 0.97)

    # 8) Metadata draft.
    meta = generate_metadata(
        transcript.text or (config.script or ""), num_titles=config.num_titles,
    )
    metadata_json = json.dumps(meta.as_dict())
    progress("metadata", 1.0)

    # Persist the measured-versus-target loudness audit beside the deliverables.
    audio_report_path = work / "audio_report.json"
    audio_report_path.write_text(json.dumps(audio_report, indent=2), encoding="utf-8")

    # Stabilize the final output path and clean intermediates.
    out_path = work / "short.mp4"
    if final_path != out_path:
        shutil.copy(str(final_path), str(out_path))
    final_path = out_path

    if not config.keep_intermediates:
        # Keep the editable SRT/ASS deliverables; only remove heavy media.
        for f in (clip, vertical, captioned, mixed, work / "normalized.mp4"):
            try:
                if f.exists() and f != final_path:
                    f.unlink()
            except OSError:
                pass

    info = probe(str(final_path))
    return ShortResult(
        clip_path=clip if config.keep_intermediates else None,
        vertical_path=vertical if config.keep_intermediates else None,
        captioned_path=captioned if config.keep_intermediates else None,
        final_path=final_path, srt_path=srt_path, ass_path=ass_path,
        transcript_json=transcript_json, metadata_json=metadata_json,
        duration=info.duration, audio_report=audio_report,
        audio_report_path=audio_report_path,
    )
