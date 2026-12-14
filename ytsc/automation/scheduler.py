"""Scheduling preparation (draft only — never auto-publishes).

Builds a posting calendar from finished exports so the user can review and
approve uploads later via the YouTube integration. Nothing here touches the
YouTube API.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence


@dataclass
class ScheduleSlot:
    export_id: int
    export_path: str
    scheduled_for: str
    title_index: int = 0

    def as_dict(self) -> dict:
        return {
            "export_id": self.export_id, "export_path": self.export_path,
            "scheduled_for": self.scheduled_for, "title_index": self.title_index,
        }


def build_schedule(
    exports: Sequence[dict],
    start_time: Optional[datetime] = None,
    interval_hours: float = 24.0,
    timezone_name: str = "UTC",
) -> list[ScheduleSlot]:
    """Distribute *exports* across evenly spaced posting slots.

    Returns a draft schedule. The user must explicitly approve each upload
    through the YouTube integration before anything is published.
    """
    if start_time is None:
        start_time = datetime.now(timezone.utc) + timedelta(hours=interval_hours)
    slots: list[ScheduleSlot] = []
    for i, ex in enumerate(exports):
        when = start_time + timedelta(hours=interval_hours * i)
        slots.append(
            ScheduleSlot(
                export_id=ex.get("id", i),
                export_path=ex.get("path", ""),
                scheduled_for=when.isoformat(),
            )
        )
    return slots


def export_schedule_json(slots: Sequence[ScheduleSlot], path: str) -> str:
    """Write the schedule draft to *path* as JSON."""
    data = {
        "timezone": "UTC",
        "note": "DRAFT schedule. Publishing requires explicit user approval.",
        "slots": [s.as_dict() for s in slots],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    return path
