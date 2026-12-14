import pytest
from scripts.drive_download import download_drive_file

def test_drive_download_rejects_bad_id_before_api_call(tmp_path):
    with pytest.raises(ValueError):
        download_drive_file('../etc/passwd',str(tmp_path/'out.mp4'))

def test_drive_download_requires_explicit_secret(monkeypatch,tmp_path):
    monkeypatch.delenv('GDRIVE_SERVICE_JSON',raising=False)
    with pytest.raises(RuntimeError,match='GDRIVE_SERVICE_JSON'):
        download_drive_file('AbCdEfGhIjKlMnOpQrSt',str(tmp_path/'out.mp4'))
