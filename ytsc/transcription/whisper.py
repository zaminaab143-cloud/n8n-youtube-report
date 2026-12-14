"""Local transcription via faster-whisper.

This backend is optional (``pip install youtube-studio-core[whisper]``).
It runs fully offline once the model is downloaded and never sends audio to
any third party.
"""

from __future__ import annotations

import threading
from typing import Optional

from ..errors import TranscriptionError
from ..logging_setup import get_logger
from .base import Segment, Transcriber, Transcript, Word

logger = get_logger(__name__)

_LOCK = threading.Lock()
_MODELS: dict[str, object] = {}


class WhisperTranscriber(Transcriber):
    name = "whisper"
    requires_model_download = True

    def __init__(self, model_size: str = "base", device: str = "auto",
                 compute_type: str = "default"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def is_available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except Exception:
            return False

    def _get_model(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # pragma: no cover - optional dep
            raise TranscriptionError(
                "faster-whisper is not installed. Run "
                "'pip install youtube-studio-core[whisper]'."
            ) from exc
        key = (self.model_size, self.device, self.compute_type)
        with _LOCK:
            if key not in _MODELS:
                logger.info("Loading Whisper model '%s' (%s/%s)",
                            self.model_size, self.device, self.compute_type)
                _MODELS[key] = WhisperModel(
                    self.model_size, device=self.device, compute_type=self.compute_type
                )
            self._model = _MODELS[key]
        return self._model

    def transcribe(self, path: str, *, language: Optional[str] = None,
                   **options) -> Transcript:
        model = self._get_model()
        try:
            segments_gen, info = model.transcribe(
                path, language=language, word_timestamps=True, beam_size=5,
                vad_filter=True,
            )
        except Exception as exc:
            raise TranscriptionError(f"Whisper transcription failed: {exc}") from exc

        segments: list[Segment] = []
        words: list[Word] = []
        for seg in segments_gen:
            seg_words: list[Word] = []
            if seg.words:
                for w in seg.words:
                    ww = Word(
                        text=w.word.strip(),
                        start=round(w.start, 3),
                        end=round(w.end, 3),
                        confidence=getattr(w, "probability", None),
                    )
                    seg_words.append(ww)
                    words.append(ww)
            else:
                ww = Word(text=seg.text.strip(), start=round(seg.start, 3),
                          end=round(seg.end, 3),
                          confidence=getattr(seg, "avg_logprob", None))
                seg_words.append(ww)
                words.append(ww)
            segments.append(
                Segment(text=seg.text.strip(), start=round(seg.start, 3),
                        end=round(seg.end, 3), words=seg_words)
            )

        return Transcript(
            language=(language or (info.language or "en")),
            segments=segments,
            words=words,
            full_text=" ".join(s.text for s in segments).strip(),
            engine="whisper",
        )
