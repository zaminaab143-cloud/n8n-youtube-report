"""Niche topic research using the official YouTube Data API search endpoint.

The free API key is optional; no scraping, private metrics, comments or hidden
analytics are accessed. Scores are relative only to the returned sample.
"""
from __future__ import annotations
import argparse
import json
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from scripts.common import load_profile, post_callback


def score_outliers(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add relative outlier score and views/day to a public metadata sample."""
    vals = [max(0, int(x.get("view_count", 0))) for x in items]
    median = statistics.median(vals) if vals else 0
    enriched = []
    for item in items:
        views = max(0, int(item.get("view_count", 0)))
        try:
            published = datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            age_days = max(1 / 24, (datetime.now(timezone.utc) - published).total_seconds() / 86400)
        except (KeyError, ValueError, TypeError):
            age_days = None
        row = dict(item)
        row["views_per_day_estimate"] = round(views / age_days, 2) if age_days else None
        row["sample_median_views"] = median
        row["relative_outlier_ratio"] = round(views / max(1, median), 3) if items else 0
        row["score_scope"] = "relative to this search result sample; not a platform-wide outlier claim"
        enriched.append(row)
    return sorted(enriched, key=lambda x: (x["relative_outlier_ratio"], x["views_per_day_estimate"] or 0), reverse=True)


def fetch_public_sample(query: str, api_key: str, max_results: int = 25) -> list[dict]:
    """Search public video metadata via YouTube Data API v3 (no comments/analytics)."""
    import requests
    max_results = min(max(1, int(max_results)), 50)
    base = "https://www.googleapis.com/youtube/v3"
    sr = requests.get(f"{base}/search", params={"part":"snippet", "type":"video", "q":query,
                      "maxResults":max_results, "key":api_key, "order":"viewCount"}, timeout=25)
    try:
        sr.raise_for_status()
    except requests.RequestException as exc:
        # The API key is a query parameter by Google's API design; never echo
        # the request URL or exception text into CI logs.
        raise RuntimeError("YouTube Data API search failed; check key, quota, and API enablement") from None
    ids = [x.get("id", {}).get("videoId") for x in sr.json().get("items", [])]
    ids = [x for x in ids if x]
    if not ids:
        return []
    vr = requests.get(f"{base}/videos", params={"part":"snippet,statistics,contentDetails", "id":",".join(ids), "key":api_key}, timeout=25)
    try:
        vr.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("YouTube Data API video lookup failed; check key, quota, and API enablement") from None
    results = []
    for x in vr.json().get("items", []):
        stats, snip = x.get("statistics", {}), x.get("snippet", {})
        results.append({"video_id":x["id"], "title":snip.get("title", ""), "description":snip.get("description", ""),
                        "channel_title":snip.get("channelTitle", ""), "published_at":snip.get("publishedAt"),
                        "view_count":int(stats.get("viewCount", 0)), "like_count":int(stats.get("likeCount", 0)) if "likeCount" in stats else None,
                        "duration":x.get("contentDetails", {}).get("duration"),
                        "url":f"https://www.youtube.com/watch?v={x['id']}"})
    return results


def research(profile: dict, api_key: str | None = None, fetcher=fetch_public_sample) -> dict:
    key = api_key or os.getenv("YOUTUBE_API_KEY")
    if not key:
        return {"status":"needs_credentials", "source":"YouTube Data API v3", "items":[],
                "message":"Set YOUTUBE_API_KEY; no scraping fallback is used."}
    topics = []
    for q in profile["outlier_search_queries"]:
        sample = fetcher(q, key)
        topics.append({"query":q, "videos":score_outliers(sample)})
    return {"status":"ok", "created_at":datetime.now(timezone.utc).isoformat(),
            "niche":profile["niche"], "method":"official YouTube Data API public metadata; sample-relative scoring",
            "topics":topics}


def main(argv=None) -> int:
    p=argparse.ArgumentParser(); p.add_argument("--output", default="artifacts/research.json"); p.add_argument("--profile"); p.add_argument("--callback", action="store_true")
    a=p.parse_args(argv); profile=load_profile(a.profile); result=research(profile)
    out=Path(a.output); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if a.callback and result["status"] == "ok": post_callback(result)
    print(json.dumps({"status":result["status"], "output":str(out), "topic_count":len(result.get("topics", []))}))
    return 0 if result["status"] == "ok" else 2

if __name__ == "__main__": raise SystemExit(main())
