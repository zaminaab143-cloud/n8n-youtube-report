"""FFmpeg / ffprobe discovery and execution helpers.

The application prefers a system-installed ffmpeg / ffprobe, then falls back
to the bundled static binary provided by the optional ``imageio-ffmpeg``
package so that a plain ``pip install`` yields a working toolchain.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Sequence

from .errors import FFmpegError, MediaError
from .logging_setup import get_logger

logger = get_logger(__name__)


def find_ffmpeg(explicit: Optional[str] = None) -> str:
    """Return a path to an ffmpeg executable.

    Order: explicit override -> PATH -> bundled imageio-ffmpeg binary.
    Raises :class:`FFmpegError` if none can be found.
    """
    if explicit:
        p = Path(explicit).expanduser()
        if not p.exists():
            raise FFmpegError(f"Explicit ffmpeg path does not exist: {p}")
        return str(p)

    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path

    try:  # pragma: no cover - depends on optional package
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover
        raise FFmpegError(
            "ffmpeg not found. Install ffmpeg (apt/brew) or "
            "'pip install imageio-ffmpeg'."
        ) from exc


def find_ffprobe(explicit: Optional[str] = None) -> Optional[str]:
    """Return a path to ffprobe if available, else ``None``.

    The application can operate without ffprobe by parsing ffmpeg output,
    so this never raises — it simply returns ``None`` when absent.
    """
    if explicit:
        p = Path(explicit).expanduser()
        if p.exists():
            return str(p)
        return None
    return shutil.which("ffprobe")


def probe_json(path: str, ffprobe: Optional[str]) -> Optional[dict]:
    """Return ffprobe JSON output for *path*, or ``None`` if unavailable."""
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning("ffprobe failed: %s", exc)
        return None


def run(
    args: Sequence[str],
    ffmpeg: Optional[str] = None,
    check: bool = True,
    timeout: Optional[float] = None,
) -> subprocess.CompletedProcess:
    """Run an ffmpeg command and return the completed process.

    Always runs with ``-y`` (overwrite) and ``-hide_banner`` and discards
    stdin. Raises :class:`FFmpegError` on failure (with stderr captured).
    """
    exe = ffmpeg or find_ffmpeg()
    cmd = [exe, "-hide_banner", "-y", *[str(a) for a in args]]
    logger.debug("Running ffmpeg: %s", " ".join(cmd))
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            input="",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - timing
        raise FFmpegError(f"ffmpeg timed out after {timeout}s") from exc

    if check and proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        # Keep the message short but useful.
        tail = "\n".join(stderr.splitlines()[-15:])
        raise FFmpegError(
            f"ffmpeg exited with code {proc.returncode}.\n{tail}",
            returncode=proc.returncode,
            stderr=stderr,
        )
    return proc


def has_lib(exe: str, lib: str) -> bool:
    """Return True if the ffmpeg build advertises support for *lib*."""
    try:
        proc = subprocess.run([exe, "-version"], capture_output=True, text=True, check=True)
        return lib in proc.stdout
    except Exception:  # pragma: no cover
        return False


def ff_version(exe: Optional[str] = None) -> str:
    """Return the ffmpeg version string."""
    exe = exe or find_ffmpeg()
    proc = subprocess.run([exe, "-version"], capture_output=True, text=True, check=True)
    return proc.stdout.splitlines()[0] if proc.stdout else "unknown"


def ensure_readable_media(path: str) -> Path:
    """Validate that *path* is a readable media file; return its Path."""
    p = Path(path).expanduser()
    if not p.exists():
        raise MediaError(f"File not found: {p}")
    if not p.is_file():
        raise MediaError(f"Not a file: {p}")
    if p.stat().st_size == 0:
        raise MediaError(f"File is empty: {p}")
    return p
