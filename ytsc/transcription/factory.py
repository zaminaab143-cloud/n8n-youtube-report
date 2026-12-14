"""Transcriber factory."""

from __future__ import annotations

from ..config import get_settings
from ..errors import TranscriptionError
from .base import Transcriber
from .mock import MockTranscriber


def get_transcriber(name: str | None = None, **options) -> Transcriber:
    """Return a transcriber by name.

    ``name`` overrides the ``YTSC_TRANSCRIBER`` setting. Supported:
      - ``"mock"``    : deterministic offline transcriber (default)
      - ``"whisper"`` : local faster-whisper backend (optional dependency)
    """
    settings = get_settings()
    name = (name or settings.transcriber or "mock").strip().lower()

    if name in ("mock", "dummy", "fake"):
        return MockTranscriber()
    if name in ("whisper", "faster-whisper", "stt"):
        from .whisper import WhisperTranscriber

        model = options.get("model_size") or settings.whisper_model or "base"
        device = options.get("device", "auto")
        compute_type = options.get("compute_type", "default")
        return WhisperTranscriber(model_size=model, device=device,
                                  compute_type=compute_type)
    raise TranscriptionError(f"Unknown transcriber: {name!r}")
