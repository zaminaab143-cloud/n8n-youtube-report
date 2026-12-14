"""Official YouTube Analytics API access using the user's OAuth credentials."""
from __future__ import annotations

from .auth import load_credentials
from ..errors import YouTubeAuthError


def _rows(response: dict) -> list[dict]:
    headers = [item["name"] for item in response.get("columnHeaders", [])]
    return [dict(zip(headers, row)) for row in response.get("rows", [])]


def fetch_retention(video_id: str, start_date: str, end_date: str, credentials=None) -> dict:
    """Fetch available per-video summary and retention from Analytics API v2.

    Empty or failed report families remain unavailable; this helper never
    fills metrics or retention rows with estimates.
    """
    creds = credentials or load_credentials()
    if not creds or not creds.valid:
        raise YouTubeAuthError("OAuth credentials missing or expired")
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise YouTubeAuthError("Install optional youtube dependencies") from exc

    service = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    base = {"ids": "channel==MINE", "startDate": start_date, "endDate": end_date,
            "filters": f"video=={video_id}"}
    errors = {}
    summary = []
    retention = []
    try:
        response = service.reports().query(
            **base,
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
        ).execute()
        summary = _rows(response)
    except Exception as exc:  # permissions/reporting availability may vary per channel
        errors["summary"] = type(exc).__name__
    try:
        response = service.reports().query(
            **base,
            metrics="audienceWatchRatio,relativeRetentionPerformance",
            dimensions="elapsedVideoTimeRatio",
            sort="elapsedVideoTimeRatio",
        ).execute()
        retention = _rows(response)
    except Exception as exc:
        errors["retention"] = type(exc).__name__

    return {
        "source": "YouTube Analytics API v2 (authenticated channel data)",
        "video_id": video_id,
        "start_date": start_date,
        "end_date": end_date,
        "summary": summary,
        "summary_available": bool(summary),
        "rows": retention,
        "retention_available": bool(retention),
        "available": bool(summary or retention),
        "errors": errors,
        "note": "Empty report rows mean data is unavailable or not yet eligible. No metrics are estimated or fabricated.",
    }
