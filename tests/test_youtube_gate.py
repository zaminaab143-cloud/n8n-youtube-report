import pytest
from ytsc.youtube.client import UploadDraft
from ytsc.errors import YouTubeUploadError

def test_upload_draft_validation_and_scheduling(tmp_path):
    video=tmp_path/'short.mp4'; video.write_bytes(b'authorized video')
    draft=UploadDraft(str(video),'A title','Description',approved=True,publish_at='2026-12-30T12:00:00Z',privacy='public')
    draft.validate()
    assert draft.privacy=='private'

def test_unapproved_upload_cannot_pass_gate():
    draft=UploadDraft('/tmp/short.mp4','A title','',approved=False)
    assert draft.is_approved_and_complete() is False
    with pytest.raises(YouTubeUploadError):
        draft.validate()
