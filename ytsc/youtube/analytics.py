"""Official YouTube Analytics API access using the user's OAuth credentials."""
from __future__ import annotations
from datetime import date,timedelta
from .auth import load_credentials
from ..errors import YouTubeAuthError


def fetch_retention(video_id: str, start_date: str, end_date: str, credentials=None) -> dict:
    """Fetch available audience-retention data; availability varies by video/channel."""
    creds=credentials or load_credentials()
    if not creds or not creds.valid: raise YouTubeAuthError("OAuth credentials missing or expired")
    try:
        from googleapiclient.discovery import build
    except ImportError as exc: raise YouTubeAuthError("Install optional youtube dependencies") from exc
    service=build("youtubeAnalytics","v2",credentials=creds,cache_discovery=False)
    response=service.reports().query(ids="channel==MINE",startDate=start_date,endDate=end_date,
      metrics="audienceWatchRatio,relativeRetentionPerformance",dimensions="elapsedVideoTimeRatio",
      filters=f"video=={video_id}",sort="elapsedVideoTimeRatio").execute()
    headers=[h["name"] for h in response.get("columnHeaders",[])]
    rows=[dict(zip(headers,r)) for r in response.get("rows",[])]
    return {"source":"YouTube Analytics API v2","video_id":video_id,"start_date":start_date,"end_date":end_date,"rows":rows,"available":bool(rows),"note":"Empty rows may indicate unavailable reporting or insufficient data; no data is fabricated."}
