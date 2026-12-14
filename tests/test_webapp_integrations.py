import json
import os
import re
from io import BytesIO
from pathlib import Path

from ytsc.webapp import create_app


def test_local_oauth_client_import_is_private_and_never_echoes_secrets(storage, settings):
    settings.account_mode = False
    settings.public_deploy = False
    settings.access_password = None
    settings.session_secret = "integration-test-session-secret"
    app = create_app(storage, settings)
    client = app.test_client()
    secret = "local-oauth-client-secret-do-not-display"
    payload = {"installed": {"client_id": "client-id.apps.googleusercontent.com",
                              "client_secret": secret,
                              "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                              "token_uri": "https://oauth2.googleapis.com/token",
                              "redirect_uris": ["http://localhost"]}}
    response = client.post("/api/youtube/client-config",
                           data={"file": (BytesIO(json.dumps(payload).encode()), "client_secret.json")},
                           content_type="multipart/form-data")
    assert response.status_code == 200
    assert secret not in response.get_data(as_text=True)
    path = settings.home / "youtube_oauth_client.json"
    assert settings.youtube_client_secret_file == str(path)
    assert json.loads(path.read_text())["installed"]["client_secret"] == secret
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    from ytsc.config import get_settings, reset_settings
    reset_settings()
    assert get_settings().youtube_client_secret_file == str(path)


def test_local_youtube_connect_starts_loopback_flow_in_background(storage, settings, monkeypatch):
    settings.account_mode = False
    settings.public_deploy = False
    settings.youtube_client_secret_file = str(settings.home / "oauth.json")
    app = create_app(storage, settings)
    client = app.test_client()
    calls = []

    class ImmediateThread:
        def __init__(self, target, **kwargs):
            self.target = target
        def start(self):
            self.target()

    monkeypatch.setattr("ytsc.webapp.threading.Thread", ImmediateThread)
    monkeypatch.setattr("ytsc.webapp.importlib.util.find_spec", lambda name: object())
    monkeypatch.setattr("ytsc.youtube.auth.authenticate_local", lambda **kwargs: calls.append(kwargs))
    response = client.post("/api/youtube/local-connect", json={})
    assert response.status_code == 202
    assert calls == [{"settings": settings}]
    state = client.get("/api/integrations").json["oauth_flow"]
    assert state["complete"] is True and state["running"] is False


def test_transcription_choice_persists_and_applies_to_new_jobs(storage, settings, monkeypatch, tmp_path):
    settings.account_mode = False
    settings.public_deploy = False
    settings.access_password = None
    settings.session_secret = "integration-test-session-secret"
    app = create_app(storage, settings)
    client = app.test_client()
    monkeypatch.setattr("ytsc.webapp.importlib.util.find_spec", lambda name: object() if name == "faster_whisper" else None)
    saved = client.post("/api/integrations/transcriber",
                        json={"transcriber": "whisper", "whisper_model": "tiny", "transcription_language": "hi"})
    assert saved.status_code == 200
    assert saved.json["transcriber"] == "whisper"
    status = client.get("/api/integrations").json
    assert status["whisper_model"] == "tiny"
    assert status["transcription_language"] == "hi"

    source = tmp_path / "owned-source.mp4"
    source.write_bytes(b"synthetic test source")
    queued = client.post("/api/jobs/short", json={"source_path": str(source), "start": 0, "end": 5})
    assert queued.status_code == 201
    config = storage.get_job(queued.json["id"]).payload["config"]
    assert config["transcriber"] == "whisper"
    assert config["whisper_model"] == "tiny"
    assert config["transcription_language"] == "hi"


def test_whisper_selection_fails_helpfully_when_extra_is_missing(storage, settings, monkeypatch):
    settings.account_mode = False
    settings.public_deploy = False
    app = create_app(storage, settings)
    client = app.test_client()
    monkeypatch.setattr("ytsc.webapp.importlib.util.find_spec", lambda _name: None)
    response = client.post("/api/integrations/transcriber",
                           json={"transcriber": "whisper", "whisper_model": "tiny", "transcription_language": "hi"})
    assert response.status_code == 409
    assert "pip install -e '.[whisper]'" in response.json["error"]


def test_public_account_mode_cannot_upload_local_oauth_client(storage, settings):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = True
    settings.cookie_secure = True
    settings.session_secret = "integration-test-session-secret"
    app = create_app(settings=settings)
    client = app.test_client()
    base = "https://studio.example.test"
    page = client.get("/register", base_url=base)
    token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
    registered = client.post("/register", base_url=base, headers={"Origin": base},
                             data={"csrf": token, "email": "integration@example.test",
                                   "password": "safe-integration-password"})
    assert registered.status_code == 302
    blocked = client.post("/api/youtube/client-config", base_url=base,
                          headers={"Origin": base}, data={})
    assert blocked.status_code == 403
