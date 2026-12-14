"""Production queue built on top of local storage.

Each "short job" represents one Short to produce. Jobs move through:
``queued`` -> ``running`` -> ``done`` (or ``failed``). Processing is
explicit and never publishes anything.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Optional

from ..config import get_settings
from ..errors import QueueError
from ..logging_setup import get_logger
from ..pipeline import ShortConfig, produce_short
from ..storage.db import Storage

logger = get_logger(__name__)

ProgressCb = Callable[[str, float], None]


class ProductionQueue:
    def __init__(self, storage: Storage, workdir: Optional[str] = None):
        self.storage = storage
        self.settings = get_settings()
        self.workdir = Path(workdir or self.settings.exports_dir)

    # ---- enqueue ----------------------------------------------------
    def add_short_job(
        self,
        source_path: str,
        start: float,
        end: float,
        config: Optional[ShortConfig] = None,
        label: Optional[str] = None,
        segment_id: Optional[int] = None,
        video_id: Optional[int] = None,
    ) -> int:
        config = config or ShortConfig()
        payload = {
            "source_path": str(Path(source_path).expanduser()),
            "start": float(start),
            "end": float(end),
            "config": config.as_dict(),
            "segment_id": segment_id,
            "video_id": video_id,
        }
        name = label or f"Short {start:.1f}s-{end:.1f}s"
        job = self.storage.add_job(name, "short", payload)
        return job.id

    def add_job_from_segment(self, segment, config: Optional[ShortConfig] = None) -> int:
        if segment.output_path:
            src = segment.output_path
        else:
            vid = self.storage.get_video(segment.video_id)
            if not vid:
                raise QueueError(f"Video {segment.video_id} not found")
            src = vid.path
        return self.add_short_job(
            src, segment.start, segment.end, config=config,
            label=segment.label or f"Segment {segment.id}",
            segment_id=segment.id, video_id=segment.video_id,
        )

    # ---- processing -------------------------------------------------
    def process_job(self, job_id: int, progress_cb: Optional[ProgressCb] = None) -> dict:
        job = self.storage.get_job(job_id)
        if not job:
            raise QueueError(f"Job {job_id} not found")
        if not self.storage.claim_job(job_id):
            raise QueueError(f"Job {job_id} is not queued/failed or is already running")
        try:
            p = job.payload
            source = p["source_path"]
            start, end = p["start"], p["end"]
            cfg = ShortConfig(**(p.get("config") or {}))
            work = self.workdir / f"job_{job_id}"
            work.mkdir(parents=True, exist_ok=True)

            def on_progress(stage: str, fraction: float) -> None:
                self.storage.update_job(
                    job_id, progress=max(0.0, min(0.99, float(fraction))),
                    message=stage,
                )
                if progress_cb:
                    progress_cb(stage, fraction)

            result = produce_short(
                source, start, end, cfg, workdir=str(work), progress_cb=on_progress
            )
            # Record the export.
            export_id = self.storage.add_export(
                path=str(result.final_path), job_id=job_id,
                segment_id=p.get("segment_id"), caption_style=cfg.caption_style,
                layout=cfg.layout, has_music=bool(cfg.music_path),
                music_path=cfg.music_path, metadata_json=result.metadata_json,
            )
            self.storage.save_metadata(
                "export", export_id, result.metadata_json, approved=False
            )
            artifacts = [
                ("video", result.final_path),
                ("captions_srt", getattr(result, "srt_path", None)),
                ("captions_ass", getattr(result, "ass_path", None)),
                ("quality_report", getattr(result, "audio_report_path", None)),
            ]
            for kind, artifact_path in artifacts:
                if artifact_path and Path(artifact_path).is_file():
                    self.storage.add_artifact(job_id, kind, str(artifact_path))
            if p.get("segment_id"):
                self.storage.update_segment(
                    p["segment_id"], output_path=str(result.final_path), status="done"
                )
            result_data = result.as_dict()
            result_data.update({
                "job_id": job_id, "status": "done",
                "output": str(result.final_path), "video_path": str(result.final_path),
                "drive_file_id": None, "drive_file_url": None,
                "niche_config_path": p.get("niche_config_path"),
                "n8n_callback_webhook": p.get("n8n_callback_webhook"),
                "quality_report": getattr(result, "audio_report", {}),
            })
            self.storage.update_job(
                job_id, status="done", progress=1.0, message="Completed",
                result=result_data,
            )
            return result_data
        except Exception as exc:  # noqa: BLE001 - record and re-raise for caller
            logger.exception("Job %s failed", job_id)
            self.storage.update_job(
                job_id, status="failed", message=str(exc)[:500]
            )
            raise

    def retry(self, job_id: int) -> dict:
        self.storage.update_job(job_id, status="queued", progress=0.0, message="Retrying")
        return self.process_job(job_id)

    # ---- queries ----------------------------------------------------
    def list_jobs(self, status: Optional[str] = None):
        return self.storage.list_jobs(status)

    def get_job(self, job_id: int):
        return self.storage.get_job(job_id)

    def stats(self) -> dict:
        jobs = self.storage.list_jobs()
        by_status: dict[str, int] = {}
        for j in jobs:
            by_status[j.status] = by_status.get(j.status, 0) + 1
        return {
            "total": len(jobs),
            "by_status": by_status,
            "exports": len(self.storage.list_exports()),
        }
