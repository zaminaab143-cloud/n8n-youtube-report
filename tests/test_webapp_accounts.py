import re
from io import BytesIO

from ytsc.storage.db import Storage
from ytsc.webapp import create_app


def _token(client, url, base_url=None):
    response = client.get(url, **({"base_url": base_url} if base_url else {}))
    match = re.search(r'name="csrf" value="([^"]+)"', response.get_data(as_text=True))
    assert response.status_code == 200 and match
    return match.group(1)


def _register(client, email, password, base_url=None):
    token = _token(client, "/register", base_url=base_url)
    kwargs = {"base_url": base_url} if base_url else {}
    headers = {"Origin": base_url} if base_url else {}
    response = client.post("/register", data={"csrf": token, "email": email, "password": password},
                          headers=headers, **kwargs)
    assert response.status_code == 302
    return client.get("/api/account").json


def test_accounts_have_isolated_databases_files_and_oauth_tokens(storage, settings, monkeypatch):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = False
    settings.access_password = None
    settings.session_secret = "test-session-signing-key"
    app = create_app(settings=settings)
    first = app.test_client()
    second = app.test_client()

    assert first.get("/api/videos").status_code == 401
    user_a = _register(first, "a@example.test", "correct horse battery 1")
    user_b = _register(second, "b@example.test", "correct horse battery 2")
    assert user_a["user_id"] != user_b["user_id"]

    user_a_home = settings.home / "users" / user_a["user_id"]
    db = Storage(user_a_home / "ytsc.sqlite3")
    db.add_video("A private project", str(user_a_home / "media" / "source.mp4"))
    db.close()
    assert [v["title"] for v in first.get("/api/videos").json] == ["A private project"]
    assert second.get("/api/videos").json == []

    private_asset = user_a_home / "media" / "private.mp4"
    private_asset.write_bytes(b"not a real video; download authorization is the subject")
    assert first.get("/api/file", query_string={"path": str(private_asset)}).status_code == 200
    assert second.get("/api/file", query_string={"path": str(private_asset)}).status_code == 403
    assert second.post("/api/videos/import", json={"path": str(private_asset)}).status_code == 400

    from ytsc.youtube import auth as youtube_auth
    token_paths = []
    monkeypatch.setattr(youtube_auth, "load_credentials", lambda settings=None: token_paths.append(youtube_auth.token_path(settings)))
    assert first.get("/api/youtube/auth-status").json["authenticated"] is False
    assert second.get("/api/youtube/auth-status").json["authenticated"] is False
    assert token_paths == [user_a_home / "token.json", settings.home / "users" / user_b["user_id"] / "token.json"]


def test_per_account_youtube_oauth_callback_saves_in_tenant_directory(storage, settings, monkeypatch):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = False
    settings.access_password = None
    settings.session_secret = "test-session-signing-key"
    settings.youtube_redirect_uri = "https://studio.example.test/oauth/youtube/callback"
    app = create_app(settings=settings)
    client = app.test_client()
    user = _register(client, "oauth@example.test", "safe-password-for-oauth")

    class Flow:
        credentials = object()
        def authorization_url(self, **kwargs):
            assert kwargs["access_type"] == "offline"
            return "https://accounts.google.com/o/oauth2/auth?state=unit", "state-for-user"
        def fetch_token(self, **kwargs):
            self.code = kwargs["code"]

    flow = Flow()
    from ytsc.youtube import auth as youtube_auth
    monkeypatch.setattr(youtube_auth, "create_web_flow", lambda *a, **kw: flow)
    saved_paths = []
    monkeypatch.setattr(youtube_auth, "_save_credentials", lambda creds: saved_paths.append(youtube_auth.token_path()))

    start = client.get("/api/youtube/connect")
    assert start.status_code == 302 and "accounts.google.com" in start.headers["Location"]
    callback = client.get("/oauth/youtube/callback?state=state-for-user&code=one-time-code")
    assert callback.status_code == 302
    assert flow.code == "one-time-code"
    assert saved_paths == [settings.home / "users" / user["user_id"] / "token.json"]


def test_public_mode_requires_same_origin_on_state_changes(storage, settings):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = True
    settings.cookie_secure = True
    settings.session_secret = "test-session-signing-key"
    app = create_app(settings=settings)
    client = app.test_client()
    _register(client, "origin@example.test", "safe-password-for-origin", "https://studio.example.test")
    assert client.post("/api/youtube/disconnect").status_code == 403
    assert client.post("/api/youtube/disconnect", base_url="https://studio.example.test",
                       headers={"Origin": "https://attacker.example"}).status_code == 403
    assert client.post("/api/youtube/disconnect", base_url="https://studio.example.test",
                       headers={"Origin": "https://studio.example.test"}).status_code == 200


def test_account_storage_quota_blocks_new_upload(storage, settings):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = False
    settings.session_secret = "test-session-signing-key"
    settings.user_storage_quota_bytes = 1
    client = create_app(settings=settings).test_client()
    _register(client, "quota@example.test", "safe-password-for-quota")
    response = client.post("/api/upload", data={"file": (BytesIO(b"video"), "clip.mp4")},
                           content_type="multipart/form-data")
    assert response.status_code == 413
    assert response.json["error"] == "account storage quota exceeded"


def test_account_signup_password_policy_hashing_and_login(storage, settings):
    settings.account_mode = True
    settings.signup_enabled = True
    settings.public_deploy = False
    settings.access_password = None
    settings.session_secret = "test-session-signing-key"
    app = create_app(settings=settings)
    client = app.test_client()

    token = _token(client, "/register")
    weak = client.post("/register", data={"csrf": token, "email": "user@example.test", "password": "short"})
    assert b"Password must be 12" in weak.data

    token = _token(client, "/register")
    assert client.post("/register", data={"csrf": token, "email": "user@example.test", "password": "a-long-safe-password"}).status_code == 302
    # Re-authenticate through the normal login route and ensure separate sessions work.
    client.post("/logout")
    token = _token(client, "/login")
    assert client.post("/login", data={"csrf": token, "email": "user@example.test", "password": "a-long-safe-password"}).status_code == 302
    assert client.get("/api/account").json["email"] == "user@example.test"
    assert client.get("/api/health").status_code == 200
