import pytest
from ytsc.youtube.client import UploadDraft
from ytsc.errors import YouTubeUploadError

def test_upload_draft_validation_and_scheduling(tmp_path):
    video=tmp_path/'short.mp4'; video.write_bytes(b'authorized video')
    draft=UploadDraft(str(video),'A title','Description',approved=True,publish_at='2026-12-30T12:00:00Z',privacy='public',made_for_kids=False)
    draft.validate()
    assert draft.privacy=='private'

def test_public_upload_is_rejected_without_an_independent_studio_release_gate(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"authorized video")
    draft = UploadDraft(str(video), "A title", "", approved=True, privacy="public", made_for_kids=False)
    with pytest.raises(YouTubeUploadError, match="must start private"):
        draft.validate()


def test_upload_payload_declares_audience_and_starts_private(tmp_path):
    from ytsc.youtube.client import YouTubeClient

    video = tmp_path / "short.mp4"
    video.write_bytes(b"authorized video")
    captured = {}

    class Request:
        def execute(self):
            return {"id": "abcDEF12345"}

    class Videos:
        def insert(self, **kwargs):
            captured.update(kwargs)
            return Request()

    class Service:
        def videos(self):
            return Videos()

    class Credentials:
        valid = True

    client = YouTubeClient(credentials=Credentials())
    client._service = Service()
    client._MediaFileUpload = lambda *args, **kwargs: (args, kwargs)
    result = client.upload(UploadDraft(str(video), "Approved title", "Description",
                                       made_for_kids=True, approved=True))
    assert result["video_id"] == "abcDEF12345"
    assert captured["body"]["status"]["privacyStatus"] == "private"
    assert captured["body"]["status"]["selfDeclaredMadeForKids"] is True
    assert "madeForKids" not in captured["body"]["status"]


def test_authorized_channel_identity_is_fetchable_for_connection_check():
    from ytsc.youtube.client import YouTubeClient

    class Request:
        def execute(self):
            return {"items": [{"id": "UC123", "snippet": {"title": "My Channel", "customUrl": "@mychannel"}}]}

    class Channels:
        def list(self, **kwargs):
            assert kwargs == {"part": "snippet", "mine": True, "maxResults": 1}
            return Request()

    class Service:
        def channels(self):
            return Channels()

    class Credentials:
        valid = True

    client = YouTubeClient(credentials=Credentials())
    client._service = Service()
    assert client.get_my_channel() == {"channel_id": "UC123", "title": "My Channel", "custom_url": "@mychannel"}


def test_audience_designation_is_required(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"authorized video")
    draft = UploadDraft(str(video), "A title", "", approved=True)
    with pytest.raises(YouTubeUploadError, match="Explicitly declare"):
        draft.validate()


def test_unapproved_upload_cannot_pass_gate():
    draft=UploadDraft('/tmp/short.mp4','A title','',approved=False)
    assert draft.is_approved_and_complete() is False
    with pytest.raises(YouTubeUploadError):
        draft.validate()
