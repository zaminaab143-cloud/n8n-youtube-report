"""Secure OAuth authentication for the YouTube Data API.

Security guarantees:
  * Client secrets are read from a local file or environment variable and are
    NEVER written to logs or to the repository.
  * Access/refresh tokens are stored in a single gitignored local file.
  * Nothing is uploaded or published without an explicit user action.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from ..config import get_settings
from ..errors import YouTubeAuthError
from ..logging_setup import get_logger

logger = get_logger(__name__)

# YouTube Data API v3 daily quota is 10,000 units; a video insert costs 1600.
DEFAULT_DAILY_QUOTA = 10000
VIDEO_INSERT_COST = 1600


def _require_oauthlib():
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: F401
        return InstalledAppFlow
    except Exception as exc:  # pragma: no cover - optional dependency
        raise YouTubeAuthError(
            "The 'youtube' extra is not installed. Run "
            "'pip install youtube-studio-core[youtube]'."
        ) from exc


def _client_config(settings) -> dict:
    """Build the installed-app OAuth config used by local loopback login."""
    secret_file = settings.youtube_client_secret_file
    if secret_file and Path(secret_file).expanduser().exists():
        import json
        with open(Path(secret_file).expanduser(), "r", encoding="utf-8") as fh:
            config = json.load(fh)
        installed = config.get("installed") if isinstance(config, dict) else None
        expected = {
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        if (not isinstance(installed, dict)
                or not all(isinstance(installed.get(key), str) and installed[key]
                           for key in ("client_id", "client_secret"))
                or any(installed.get(key) != value for key, value in expected.items())):
            raise YouTubeAuthError("OAuth file must be a valid Google Desktop client JSON")
        return config
    client_id = settings.youtube_client_id
    client_secret = settings.youtube_client_secret
    if client_id and client_secret:
        return {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        }
    raise YouTubeAuthError(
        "No YouTube OAuth credentials configured. Set "
        "YTSC_YOUTUBE_CLIENT_SECRET_FILE or YTSC_YOUTUBE_CLIENT_ID/SECRET."
    )


def create_web_flow(redirect_uri: str, settings=None):
    """Build OAuth flow for a per-account web callback (requires a Web client)."""
    settings = settings or get_settings()
    try:
        from google_auth_oauthlib.flow import Flow
    except Exception as exc:  # pragma: no cover - optional dependency
        raise YouTubeAuthError("Install the YouTube extra to connect a channel") from exc
    if settings.youtube_client_id and settings.youtube_client_secret and not settings.youtube_client_secret_file:
        config = {"web": {
            "client_id": settings.youtube_client_id,
            "client_secret": settings.youtube_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri],
        }}
    else:
        config = _client_config(settings)
    if "web" not in config:
        # Client type is enforced by Google; installed-app clients cannot be used
        # as hosted redirect clients, even if the redirect URI is overridden.
        raise YouTubeAuthError("Hosted sign-in needs an OAuth client of type Web application; configure its JSON in YTSC_YOUTUBE_CLIENT_SECRET_FILE")
    return Flow.from_client_config(config, scopes=settings.youtube_scopes, redirect_uri=redirect_uri)


def token_path(settings=None) -> Path:
    settings = settings or get_settings()
    try:
        from flask import g, has_request_context
        if has_request_context() and getattr(g, "tenant_home", None) is not None:
            return Path(g.tenant_home) / "token.json"
    except ImportError:  # Flask is a core dependency, but CLI imports stay safe.
        pass
    return settings.home / "token.json"


def authenticate_local(scopes=None, port: int = 8765, settings=None):
    """Run Google's installed-app loopback OAuth flow and save credentials.

    This is the supported interactive path: redirect occurs to a temporary
    localhost listener on the user's own machine, not to an exposed web host.
    """
    settings = settings or get_settings()
    scopes = scopes or settings.youtube_scopes
    InstalledAppFlow = _require_oauthlib()
    flow = InstalledAppFlow.from_client_config(_client_config(settings), scopes=scopes)
    try:
        creds = flow.run_local_server(host="localhost", port=port, open_browser=True,
                                      authorization_prompt_message="Open this URL to authorize: {url}",
                                      success_message="YouTube Studio Core is connected. You may close this browser tab.")
    except Exception:
        raise YouTubeAuthError("Local OAuth flow failed; verify the Desktop OAuth client configuration") from None
    _save_credentials(creds, settings=settings)
    return creds


def _save_credentials(creds, settings=None) -> None:
    import json

    data = {
        "token": creds.token,
        "refresh_token": getattr(creds, "refresh_token", None),
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": creds.scopes,
    }
    path = token_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    # Token file must stay private (gitignored too).
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover
        pass


def load_credentials(settings=None):
    """Load persisted credentials, refreshing if expired (requires secret)."""
    settings = settings or get_settings()
    path = token_path(settings)
    if not path.exists():
        return None
    try:
        from google.oauth2.credentials import Credentials
    except Exception as exc:  # pragma: no cover - optional dependency
        raise YouTubeAuthError(
            "The 'youtube' extra is not installed."
        ) from exc
    import json

    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    creds = Credentials(
        token=data.get("token"),
        refresh_token=data.get("refresh_token"),
        token_uri=data.get("token_uri"),
        client_id=data.get("client_id"),
        client_secret=data.get("client_secret"),
        scopes=data.get("scopes"),
    )
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(_get_request())
            _save_credentials(creds, settings=settings)
        except Exception:  # pragma: no cover - network
            logger.warning("Could not refresh OAuth token; reauthorize if needed")
    return creds


def _get_request():  # pragma: no cover - optional dependency
    from google.auth.transport.requests import Request

    return Request()


def is_authenticated(settings=None) -> bool:
    try:
        creds = load_credentials(settings=settings)
    except Exception:
        return False
    return bool(creds and creds.valid)
