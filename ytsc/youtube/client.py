"""YouTube Data API v3 client (upload / schedule / quota).

Uploads and scheduling require EXPLICIT user approval — this module never
publishes on its own. It also enforces the API quota so the user is never
misled into thinking uploads are unlimited / free beyond the quota.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..errors import YouTubeAuthError, YouTubeUploadError
from ..logging_setup import get_logger
from .auth import VIDEO_INSERT_COST, load_credentials

logger = get_logger(__name__)


@dataclass
class UploadDraft:
    """A reviewed upload draft that can only start private (or schedule privately).

    Must be approved by the user before :meth:`YouTubeClient.upload` is called.
    The tool never makes an upload public; visibility changes happen manually
    in YouTube Studio after the operator's separate review.
    """

    video_path: str
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    category_id: str = "22"  # People & Blogs
    privacy: str = "private"  # scheduled uploads are also forced to private
    publish_at: Optional[str] = None  # ISO datetime for scheduling
    made_for_kids: Optional[bool] = None
    approved: bool = False

    def validate(self) -> None:
        if not self.approved:
            raise YouTubeUploadError("Draft must be explicitly approved before upload.")
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title) > 100:
            raise YouTubeUploadError("Title must be 1-100 non-whitespace characters.")
        if not isinstance(self.description, str) or len(self.description) > 5000:
            raise YouTubeUploadError("Description must be text no longer than 5,000 characters.")
        if (not isinstance(self.tags, list) or any(not isinstance(tag, str) for tag in self.tags)
                or sum(len(tag) for tag in self.tags) + max(0, len(self.tags) - 1) > 500):
            raise YouTubeUploadError("Tags must be text values totaling no more than 500 characters.")
        if not isinstance(self.video_path, (str, Path)) or not self.video_path:
            raise YouTubeUploadError("No video file specified.")
        if not Path(self.video_path).expanduser().is_file():
            raise YouTubeUploadError("Video file does not exist or is not a regular file.")
        if self.privacy not in ("private", "unlisted", "public"):
            raise YouTubeUploadError("Invalid privacy status.")
        if not isinstance(self.made_for_kids, bool):
            raise YouTubeUploadError("Explicitly declare whether this video is made for kids before upload.")
        if self.publish_at:
            try:
                scheduled = datetime.fromisoformat(self.publish_at.replace("Z", "+00:00"))
            except (AttributeError, ValueError) as exc:
                raise YouTubeUploadError("publish_at must be an ISO/RFC3339 timestamp") from exc
            if scheduled.tzinfo is None:
                raise YouTubeUploadError("publish_at must include a timezone")
            if scheduled <= datetime.now(timezone.utc):
                raise YouTubeUploadError("publish_at must be in the future")
            # Scheduling requires private privacy.
            self.privacy = "private"
        if self.privacy != "private":
            raise YouTubeUploadError("Uploads must start private. Review and change visibility later in YouTube Studio.")

    def is_approved_and_complete(self) -> bool:
        return bool(self.approved and self.title and self.video_path)


class YouTubeClient:
    def __init__(self, credentials=None):
        self.credentials = credentials or load_credentials()
        if not self.credentials or not self.credentials.valid:
            raise YouTubeAuthError(
                "Not authenticated. Run the OAuth flow first "
                "(get_authorization_url -> exchange_code)."
            )
        self._service = None

    def _get_service(self):
        if self._service is not None:
            return self._service
        try:
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload
        except Exception as exc:  # pragma: no cover - optional dependency
            raise YouTubeAuthError(
                "The 'youtube' extra is not installed."
            ) from exc
        self._service = build(
            "youtube", "v3", credentials=self.credentials,
            cache_discovery=False,
        )
        self._MediaFileUpload = MediaFileUpload
        return self._service

    def quota_cost_for_upload(self) -> int:
        """Units this single upload will consume from the daily quota."""
        return VIDEO_INSERT_COST

    def get_my_channel(self) -> dict:
        """Return the basic identity of the channel authorized by this token."""
        service = self._get_service()
        try:
            response = service.channels().list(
                part="snippet", mine=True, maxResults=1
            ).execute()
        except Exception:
            raise YouTubeAuthError("Could not read the authorized YouTube channel; verify API enablement and channel access") from None
        channels = response.get("items") or []
        if not channels:
            raise YouTubeAuthError("No YouTube channel was returned for the authorized Google account")
        item = channels[0]
        snippet = item.get("snippet") or {}
        return {"channel_id": item.get("id"), "title": snippet.get("title"),
                "custom_url": snippet.get("customUrl")}

    def get_quota(self) -> dict:
        """Return quota guidance (the API does not expose live usage)."""
        return {
            "daily_quota_units": 10000,
            "upload_cost_units": VIDEO_INSERT_COST,
            "max_uploads_per_day_estimate": 10000 // VIDEO_INSERT_COST,
            "note": "YouTube Data API v3 enforces a 10,000 unit/day quota. "
                    "Each upload costs 1,600 units. Plan accordingly — uploads "
                    "are NOT unlimited or free beyond the quota.",
        }

    def upload_captions(self, video_id: str, srt_path: str, language: str = "en",
                        name: str = "English captions", is_draft: bool = False) -> dict:
        """Insert an SRT caption track for an already-uploaded video."""
        path = Path(srt_path).expanduser()
        if not video_id or not path.is_file():
            raise YouTubeUploadError("A video_id and existing SRT file are required")
        service = self._get_service()
        try:
            media = self._MediaFileUpload(str(path), mimetype="application/octet-stream",
                                          resumable=True)
            response = service.captions().insert(
                part="snippet",
                body={"snippet": {"videoId": video_id, "language": language,
                                   "name": name, "isDraft": bool(is_draft)}},
                media_body=media,
            ).execute()
        except Exception:  # pragma: no cover - live API
            raise YouTubeUploadError("Caption upload failed; check OAuth scopes, channel access, and quota") from None
        return {"caption_id": response.get("id"), "video_id": video_id,
                "language": language, "is_draft": bool(is_draft)}

    def upload(self, draft: UploadDraft) -> dict:
        """Upload (and optionally schedule) a *pre-approved* draft.

        Raises if the draft has not been explicitly approved, enforcing the
        human-in-the-loop requirement.
        """
        if not draft.approved:
            raise YouTubeUploadError(
                "Refusing to upload: draft is not approved. Require explicit "
                "user approval before publishing."
            )
        draft.validate()
        service = self._get_service()
        body = {
            "snippet": {
                "title": draft.title,
                "description": draft.description,
                "tags": draft.tags,
                "categoryId": draft.category_id,
            },
            "status": {
                "privacyStatus": draft.privacy,
                "selfDeclaredMadeForKids": draft.made_for_kids,
            },
        }
        if draft.publish_at:
            body["status"]["publishAt"] = draft.publish_at
            body["status"]["privacyStatus"] = "private"

        try:
            media = self._MediaFileUpload(
                draft.video_path, chunksize=-1, resumable=True
            )
            request = service.videos().insert(
                part="snippet,status", body=body, media_body=media
            )
            response = request.execute()
        except Exception:  # pragma: no cover - network
            raise YouTubeUploadError("Upload failed; check OAuth, channel permissions, quota, and video file") from None
        video_id = response.get("id")
        logger.info("Uploaded video id=%s (approved draft)", video_id)
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "scheduled": bool(draft.publish_at),
        }
