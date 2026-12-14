"""Shared validated niche and callback configuration."""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
_SOURCE_PROFILE = ROOT / "config" / "niche_profile.json"
if _SOURCE_PROFILE.is_file():
    DEFAULT_PROFILE = _SOURCE_PROFILE
else:
    import sysconfig
    DEFAULT_PROFILE = Path(sysconfig.get_path("data")) / "share" / "youtube-studio-core" / "config" / "niche_profile.json"


def load_profile(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path or os.environ.get("YTSC_NICHE_PROFILE", DEFAULT_PROFILE))
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load niche profile {p}: {exc}") from exc
    required = {"channel_name": str, "niche": str, "language": str,
                "target_wpm": (int, float), "max_flat_zone_seconds": (int, float),
                "visual_cut_interval_seconds": (int, float), "hook_archetypes": list,
                "outlier_search_queries": list, "compliance_rules": list}
    for key, typ in required.items():
        if key not in data or not isinstance(data[key], typ):
            raise ValueError(f"Invalid niche profile field: {key}")
    if not 80 <= data["target_wpm"] <= 240:
        raise ValueError("target_wpm must be between 80 and 240")
    for key in ("max_flat_zone_seconds", "visual_cut_interval_seconds"):
        if data[key] <= 0:
            raise ValueError(f"{key} must be positive")
    return data


def post_callback(payload: dict, url: str | None = None, token: str | None = None) -> bool:
    """POST JSON callback if configured. Returns False when deliberately skipped."""
    url = url or os.environ.get("YTSC_RESEARCH_CALLBACK_URL") or os.environ.get("N8N_RESEARCH_WEBHOOK_URL")
    token = token or os.environ.get("YTSC_CALLBACK_TOKEN")
    if not url:
        return False
    import requests
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        # A webhook URL may itself contain sensitive query parameters.
        raise RuntimeError("Callback request failed; endpoint details redacted") from None
    return True
