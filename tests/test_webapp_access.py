import re
from types import SimpleNamespace

from ytsc.webapp import create_app


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_shared_access_password_login_csrf_logout_and_path_confinement(storage, settings, tmp_path):
    settings.access_password = "correct horse battery staple"
    settings.session_secret = "test-only-signing-secret"
    app = create_app(storage, settings)
    client = app.test_client()

    # Health can be monitored, but UI and data APIs require an authenticated session.
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/videos").status_code == 401
    assert client.get("/").status_code == 302
    login = client.get("/login")
    token = _csrf(login.get_data(as_text=True))
    bad = client.post("/login", data={"password": "wrong", "csrf": token})
    assert b"Sign-in failed" in bad.data

    token = _csrf(client.get("/login").get_data(as_text=True))
    assert client.post("/login", data={"password": settings.access_password, "csrf": token}).status_code == 302
    assert client.get("/api/videos").status_code == 200

    cross_origin = client.post("/api/story", json={"topic": "x"}, headers={"Origin": "https://attacker.invalid"})
    assert cross_origin.status_code == 403

    outside = tmp_path / "host-secret.mp4"
    outside.write_bytes(b"not a valid video")
    refused = client.post("/api/videos/import", json={"path": str(outside)})
    assert refused.status_code == 400
    token_file = settings.home / "token.json"
    token_file.write_text("secret oauth material")
    assert client.get("/api/file", query_string={"path": str(token_file)}).status_code == 403
    managed = settings.media_dir / "user-upload.mp4"
    managed.write_bytes(b"user video")
    assert client.get("/api/file", query_string={"path": str(managed)}).status_code == 200
    assert client.post("/logout").status_code == 302
    assert client.get("/api/videos").status_code == 401


def test_public_deploy_requires_password_signing_secret_and_secure_cookies(storage, settings):
    settings.public_deploy = True
    settings.access_password = None
    try:
        create_app(storage, settings)
    except RuntimeError as exc:
        assert "YTSC_ACCOUNT_MODE" in str(exc)
    else:
        raise AssertionError("public deployment without access controls must fail closed")


def test_cli_refuses_public_bind_without_auth_or_secure_cookie(settings, monkeypatch, capsys):
    from ytsc import cli
    settings.access_password = None
    settings.session_secret = None
    settings.cookie_secure = False
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    result = cli._cmd_serve(SimpleNamespace(host="0.0.0.0", port=8000, debug=False))
    assert result == 2
    assert "Refusing non-local bind" in capsys.readouterr().err
