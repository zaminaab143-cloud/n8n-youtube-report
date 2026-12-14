"""Deterministic, offline mock transcriber.

Produces a stable, time-aligned transcript so the rest of the pipeline
(captions, highlighting, metadata) can be developed and tested without a
GPU or model downloads. Real transcription is available via the ``whisper``
backend.
"""

from __future__ import annotations

import math
import re
from typing import Optional, Sequence

from ..logging_setup import get_logger
from ..video.probe import probe
from .base import Segment, Transcriber, Transcript, Word

logger = get_logger(__name__)

DEFAULT_SCRIPT = (
    "Welcome back to the channel. Today we are building something useful.\n"
    "This is the fastest way to grow your audience in twenty twenty five.\n"
    "Stay with me because the third tip is the one nobody talks about.\n"
    "Let's get into it and I will show you exactly how it works."
)


def _tokenize(text: str) -> list[str]:
    return [t for t in re.split(r"\s+", text.strip()) if t]


class MockTranscriber(Transcriber):
    name = "mock"
    requires_model_download = False

    def is_available(self) -> bool:
        return True

    def transcribe(
        self,
        path: str,
        *,
        script: Optional[str] = None,
        language: str = "en",
        words_per_minute: float = 150.0,
        **options,
    ) -> Transcript:
        info = probe(path)
        duration = max(1.0, info.duration)
        text = (script or DEFAULT_SCRIPT).strip()
        tokens = _tokenize(text)
        if not tokens:
            tokens = _tokenize(DEFAULT_SCRIPT)

        # Distribute tokens evenly across the clip duration.
        n = len(tokens)
        avg_word_dur = duration / max(1, n)
        # Add natural-ish pacing: longer words take slightly more time.
        weights = [0.6 + min(1.4, len(t) / 6.0) for t in tokens]
        total_w = sum(weights)
        words: list[Word] = []
        cursor = 0.0
        for tok, w in zip(tokens, weights):
            dur = duration * (w / total_w)
            end = cursor + dur
            # Emphasize keywords: capitalized words or every 6th token.
            highlight = tok[:1].isupper() or (tokens.index(tok) % 6 == 5)
            words.append(
                Word(text=tok, start=round(cursor, 3), end=round(end, 3),
                     confidence=0.99, highlight=highlight)
            )
            cursor = end

        # Group words into sentence-like segments (by source newlines / pauses).
        segments: list[Segment] = []
        buf: list[Word] = []
        buf_text: list[str] = []
        for w in words:
            buf.append(w)
            buf_text.append(w.text)
            if w.text.rstrip().endswith((".", "!", "?", ",")) or len(buf) >= 14:
                seg_text = " ".join(buf_text)
                segments.append(
                    Segment(text=seg_text, start=buf[0].start, end=buf[-1].end, words=list(buf))
                )
                buf = []
                buf_text = []
        if buf:
            segments.append(
                Segment(text=" ".join(buf_text), start=buf[0].start, end=buf[-1].end,
                        words=list(buf))
            )

        logger.info("Mock transcript: %d words, %d segments", len(words), len(segments))
        return Transcript(
            language=language,
            segments=segments,
            words=words,
            full_text=" ".join(tokens),
            engine="mock",
        )
