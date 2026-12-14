"""Metadata data models."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MetadataDraft:
    titles: list[str] = field(default_factory=list)
    description: str = ""
    tags: list[str] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    pinned_comment: str = ""
    thumbnail_concepts: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    engine: str = "heuristic"
    notes: str = (
        "Draft only — review and edit before publishing. Human approval required."
    )

    def as_dict(self) -> dict:
        return {
            "titles": self.titles,
            "description": self.description,
            "tags": self.tags,
            "hashtags": self.hashtags,
            "pinned_comment": self.pinned_comment,
            "thumbnail_concepts": self.thumbnail_concepts,
            "keywords": self.keywords,
            "engine": self.engine,
            "notes": self.notes,
        }
