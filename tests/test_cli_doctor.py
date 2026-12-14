from copy import deepcopy

from ytsc import cli


def test_doctor_reports_synthetic_transcription_and_missing_oauth(settings, monkeypatch, capsys):
    doctor_settings = deepcopy(settings)
    doctor_settings.transcriber = "mock"
    doctor_settings.youtube_client_secret_file = None
    doctor_settings.youtube_client_id = None
    doctor_settings.youtube_client_secret = None
    monkeypatch.setattr(cli, "get_settings", lambda: doctor_settings)

    assert cli._cmd_doctor(None) == 1
    output = capsys.readouterr().out
    assert "Demo transcription is active" in output
    assert "YouTube OAuth client is not configured" in output
    assert "No network calls were made" in output


def test_doctor_reports_whisper_setup_without_network(settings, monkeypatch, capsys):
    doctor_settings = deepcopy(settings)
    doctor_settings.transcriber = "whisper"
    doctor_settings.whisper_model = "tiny"
    doctor_settings.youtube_client_secret_file = None
    doctor_settings.youtube_client_id = "fake-client-id"
    doctor_settings.youtube_client_secret = "do-not-print-this-secret"
    monkeypatch.setattr(cli, "get_settings", lambda: doctor_settings)

    cli._cmd_doctor(None)
    output = capsys.readouterr().out
    assert "Local Whisper package" in output or "Whisper selected but faster-whisper is not installed" in output
    assert "do-not-print-this-secret" not in output
