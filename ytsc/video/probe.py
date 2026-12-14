"""Video inspection / probing.

Uses ffprobe when available (most accurate), otherwise parses the output of
``ffmpeg -i`` so the tool works everywhere ffmpeg exists.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..errors import MediaError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, find_ffprobe, probe_json
from ..logging_setup import get_logger

logger = get_logger(__name__)

_DURATION_RE = re.compile(r"Duration:\s*(\d{2}):(\d{2}):(\d{2})\.(\d+)")
_STREAM_RE = re.compile(r"Stream #(\d+):(\d+).*?:\s*(Video|Audio):\s*([\w.-]+)")
_RES_RE = re.compile(r"(\d{3,5})x(\d{3,5})")
_FPS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*fps")


@dataclass
class VideoInfo:
    path: str
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    has_audio: bool = False
    bitrate: int = 0
    size_bytes: int = 0
    probe_source: str = "unknown"

    @property
    def aspect_ratio(self) -> float:
        if not self.height:
            return 0.0
        return self.width / self.height

    @property
    def is_vertical(self) -> bool:
        return self.height >= self.width

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "duration": round(self.duration, 3),
            "width": self.width,
            "height": self.height,
            "fps": round(self.fps, 3),
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "has_audio": self.has_audio,
            "bitrate": self.bitrate,
            "size_bytes": self.size_bytes,
            "probe_source": self.probe_source,
        }


def _parse_ffmpeg_output(text: str) -> dict:
    """Parse ``ffmpeg -i`` stderr into a metadata dict (best-effort)."""
    info: dict = {
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "video_codec": "",
        "audio_codec": "",
        "has_audio": False,
        "bitrate": 0,
    }
    dur = _DURATION_RE.search(text)
    if dur:
        h, m, s = (int(dur.group(i)) for i in (1, 2, 3))
        fraction = float("0." + dur.group(4))
        info["duration"] = h * 3600 + m * 60 + s + fraction

    # Bitrate
    mb = re.search(r"bitrate:\s*(\d+)\s*kb/s", text)
    if mb:
        info["bitrate"] = int(mb.group(1)) * 1000

    for line in text.splitlines():
        sm = _STREAM_RE.search(line)
        if not sm:
            continue
        kind = sm.group(3)
        codec = sm.group(4)
        if kind == "Video":
            info["video_codec"] = codec
            res = _RES_RE.search(line)
            if res:
                info["width"], info["height"] = int(res.group(1)), int(res.group(2))
            fps = _FPS_RE.search(line)
            if fps:
                info["fps"] = float(fps.group(1))
        elif kind == "Audio":
            info["audio_codec"] = codec
            info["has_audio"] = True
    return info


def _from_ffprobe(data: dict) -> dict:
    out: dict = {
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "video_codec": "",
        "audio_codec": "",
        "has_audio": False,
        "bitrate": 0,
    }
    fmt = data.get("format", {})
    if fmt.get("duration"):
        try:
            out["duration"] = float(fmt["duration"])
        except (TypeError, ValueError):
            pass
    if fmt.get("bit_rate"):
        try:
            out["bitrate"] = int(fmt["bit_rate"])
        except (TypeError, ValueError):
            pass

    for stream in data.get("streams", []):
        codec_type = stream.get("codec_type")
        if codec_type == "video" and not out["video_codec"]:
            out["video_codec"] = stream.get("codec_name", "")
            out["width"] = int(stream.get("width", 0) or 0)
            out["height"] = int(stream.get("height", 0) or 0)
            fr = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
            if fr:
                try:
                    num, den = fr.split("/")
                    den_f = float(den) or 1.0
                    out["fps"] = float(num) / den_f
                except (ValueError, ZeroDivisionError):
                    pass
        elif codec_type == "audio":
            out["audio_codec"] = stream.get("codec_name", "")
            out["has_audio"] = True
    return out


def probe(path: str) -> VideoInfo:
    """Inspect *path* and return a :class:`VideoInfo`."""
    p = ensure_readable_media(path)
    ffprobe = find_ffprobe()
    data = probe_json(str(p), ffprobe) if ffprobe else None

    if data:
        meta = _from_ffprobe(data)
        source = "ffprobe"
    else:
        # Fall back to parsing ffmpeg -i output.
        exe = find_ffmpeg()
        from ..ffmpeg import run

        proc = run([], ffmpeg=exe, check=False)  # no-op safety
        try:
            proc = run(["-i", str(p)], ffmpeg=exe, check=False)
        except Exception as exc:  # pragma: no cover
            raise MediaError(f"Could not probe video: {exc}") from exc
        meta = _parse_ffmpeg_output(proc.stderr)
        source = "ffmpeg-parse"

    stat = p.stat()
    info = VideoInfo(path=str(p), size_bytes=stat.st_size, probe_source=source, **meta)
    logger.info(
        "Probed %s: %dx%d, %.2fs, %s, audio=%s (%s)",
        p.name,
        info.width,
        info.height,
        info.duration,
        info.video_codec,
        info.has_audio,
        source,
    )
    return info
