"""Transcription data models and the transcriber interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence


@dataclass
class Word:
    text: str
    start: float
    end: float
    confidence: Optional[float] = None
    # Whether this word should be visually emphasized (e.g. a keyword).
    highlight: bool = False

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "confidence": self.confidence,
            "highlight": self.highlight,
        }


@dataclass
class Segment:
    text: str
    start: float
    end: float
    words: list[Word] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "words": [w.as_dict() for w in self.words],
        }


@dataclass
class Transcript:
    language: str
    segments: list[Segment] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    full_text: str = ""
    engine: str = "unknown"

    @property
    def text(self) -> str:
        if self.full_text:
            return self.full_text
        return " ".join(s.text for s in self.segments).strip()

    def as_dict(self) -> dict:
        return {
            "language": self.language,
            "engine": self.engine,
            "full_text": self.text,
            "segments": [s.as_dict() for s in self.segments],
            "words": [w.as_dict() for w in self.words],
        }


class Transcriber:
    """Interface all transcription backends implement."""

    name: str = "base"
    requires_model_download: bool = False

    def transcribe(self, path: str, **options) -> Transcript:
        raise NotImplementedError

    def is_available(self) -> bool:
        return True
