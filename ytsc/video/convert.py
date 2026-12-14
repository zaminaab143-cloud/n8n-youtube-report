"""Convert any video to a vertical 9:16 Short (default 1080x1920)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..errors import MediaError
from ..ffmpeg import ensure_readable_media, find_ffmpeg, run
from ..logging_setup import get_logger
from .effects import apply_fade

logger = get_logger(__name__)

VALID_LAYOUTS = ("blur", "center", "pad", "fill")


def _build_filter(width: int, height: int, layout: str, blur_sigma: float) -> str:
    """Return an ffmpeg video filter string producing a WxH vertical frame."""
    if layout == "center" or layout == "fill":
        # Scale up to cover, then center-crop to target (fills frame).
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}"
        )
    if layout == "pad":
        # Contain within the frame, letterbox with a solid background.
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
        )
    if layout == "blur":
        # Blurred, scaled-up copy as background + sharp centered foreground.
        bg = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},gblur=sigma={blur_sigma}[bg]"
        )
        fg = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease[fg]"
        )
        ov = f"[bg][fg]overlay=(W-w)/2:(H-h)/2[out]"
        return f"{bg};{fg};{ov}"
    raise MediaError(f"Unknown layout: {layout!r}")


def to_vertical(
    input_path: str,
    output_path: str,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    layout: str = "blur",
    blur_sigma: float = 18.0,
    crf: int = 23,
    preset: str = "medium",
    video_codec: str = "libx264",
    audio_codec: str = "aac",
    fade: bool = False,
    fade_in: float = 0.4,
    fade_out: float = 0.4,
) -> Path:
    """Convert *input_path* to a vertical Short and write *output_path*.

    *layout* controls how the source is fit:
      - ``blur``  : blurred zoom background + sharp centered foreground (default)
      - ``center``: center-crop to fill the frame
      - ``pad``   : contain with black letterbox bars
      - ``fill``  : same as center (scale to cover + crop)

    When *fade* is True, gentle fade-in/out is applied at the ends.
    """
    if layout not in VALID_LAYOUTS:
        raise MediaError(
            f"layout must be one of {VALID_LAYOUTS}, got {layout!r}"
        )
    try:
        width, height, fps, crf = int(width), int(height), int(fps), int(crf)
        blur_sigma = float(blur_sigma)
    except (TypeError, ValueError) as exc:
        raise MediaError("width, height, fps, CRF and blur sigma must be numeric") from exc
    if not 0 < blur_sigma <= 100:
        raise MediaError("blur sigma must be between 0 and 100")
    src = ensure_readable_media(input_path)
    out = Path(output_path).expanduser()
    if out.resolve() == src.resolve():
        raise MediaError("Refusing to overwrite the original source video")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    if width < 2 or height < 2 or width % 2 or height % 2:
        raise MediaError("Output width and height must be positive even integers")
    if not 1 <= fps <= 120 or not 0 <= crf <= 51:
        raise MediaError("fps must be 1..120 and CRF must be 0..51")
    vf = _build_filter(width, height, layout, blur_sigma)
    # Blur uses two filter inputs and therefore requires filter_complex/map.
    # Force a constant frame rate and faststart for mobile playback.
    exe = find_ffmpeg()
    filter_option = "-filter_complex" if layout == "blur" else "-vf"
    args = ["-i", str(src), filter_option, vf]
    if layout == "blur":
        args += ["-map", "[out]", "-map", "0:a?"]
    args += ["-r", str(fps), "-c:v", video_codec, "-preset", preset,
             "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", audio_codec,
             "-movflags", "+faststart", str(out)]
    run(args, ffmpeg=exe, timeout=1200)

    if not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Vertical conversion failed: {out}")

    if fade:
        faded = out.with_name(out.stem + ".fade-temp" + out.suffix)
        apply_fade(
            str(out), str(faded), fade_in=fade_in, fade_out=fade_out,
            video_codec=video_codec, audio_codec=audio_codec, crf=crf, preset=preset,
        )
        faded.replace(out)

    logger.info("Converted %s -> vertical %dx%d (%s)", src.name, width, height, layout)
    return out
