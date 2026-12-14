"""Batch processing: turn one long video into many Shorts."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import get_settings
from ..logging_setup import get_logger
from ..pipeline import ShortConfig
from ..storage.db import Storage
from ..video.convert import VALID_LAYOUTS
from ..video.detect import detect_segments
from .queue import ProductionQueue

logger = get_logger(__name__)


def batch_process(
    source_path: str,
    storage: Storage,
    *,
    config: Optional[ShortConfig] = None,
    min_duration: float = 20.0,
    max_duration: float = 60.0,
    target_duration: float = 45.0,
    scene_threshold: float = 0.35,
    max_shorts: Optional[int] = None,
    auto_run: bool = False,
    video_id: Optional[int] = None,
    workdir: Optional[str] = None,
) -> list[int]:
    """Detect candidate segments and enqueue a Short job for each.

    Returns the list of created job IDs. With ``auto_run=True`` the jobs are
    processed immediately (sequentially). Otherwise they sit in the queue
    for later / manual review.
    """
    config = config or ShortConfig()
    src = Path(source_path).expanduser()
    if not src.exists():
        raise FileNotFoundError(src)

    segments = detect_segments(
        str(src), min_duration=min_duration, max_duration=max_duration,
        target_duration=target_duration, scene_threshold=scene_threshold,
    )
    if max_shorts:
        segments = segments[:max_shorts]

    queue = ProductionQueue(storage, workdir=workdir)
    job_ids: list[int] = []
    for i, seg in enumerate(segments, 1):
        jid = queue.add_short_job(
            str(src), seg.start, seg.end, config=config,
            label=f"Auto Short #{i} ({seg.duration:.0f}s)", video_id=video_id,
        )
        job_ids.append(jid)
        # Persist detected segment when the source is already registered.
        # A direct-path batch still works without creating an orphan FK row.
        if video_id is not None:
            storage.add_segment(video_id, seg.start, seg.end, label=f"Auto #{i}")

    logger.info("Enqueued %d Short jobs from %s", len(job_ids), src.name)

    if auto_run:
        for jid in job_ids:
            try:
                queue.process_job(jid)
            except Exception as exc:  # noqa: BLE001
                logger.error("Batch job %s failed: %s", jid, exc)

    return job_ids


def batch_process_many(
    source_paths: list[str], storage: Storage, *,
    config: Optional[ShortConfig] = None, auto_run: bool = False,
    min_duration: float = 20.0, max_duration: float = 60.0,
    target_duration: float = 45.0, scene_threshold: float = 0.35,
    max_shorts_per_video: Optional[int] = None,
    workdir: Optional[str] = None,
) -> dict[str, list[int]]:
    """Enqueue candidates from each provided video without deleting sources."""
    if not source_paths:
        raise ValueError("At least one video path is required")
    results: dict[str, list[int]] = {}
    for path in source_paths:
        results[str(Path(path).expanduser())] = batch_process(
            path, storage, config=config, auto_run=auto_run,
            min_duration=min_duration, max_duration=max_duration,
            target_duration=target_duration, scene_threshold=scene_threshold,
            max_shorts=max_shorts_per_video, workdir=workdir,
        )
    return results


def run_queue(queue: ProductionQueue) -> dict:
    """Process every queued job until the queue is empty."""
    pending = queue.list_jobs("queued")
    done = 0
    failed = 0
    for job in pending:
        try:
            queue.process_job(job.id)
            done += 1
        except Exception:
            failed += 1
    return {"processed": len(pending), "succeeded": done, "failed": failed}
