"""Tests: video inspection / probing."""

from ytsc.errors import MediaError
from ytsc.video.probe import probe


def test_probe_basic(sample_video):
    info = probe(str(sample_video))
    assert info.duration >= 9.5
    assert info.width == 1280
    assert info.height == 720
    assert info.has_audio is True
    assert info.video_codec
    assert info.size_bytes > 0
    assert info.probe_source in ("ffprobe", "ffmpeg-parse")


def test_probe_nonexistent_raises():
    import pytest
    from pathlib import Path

    with pytest.raises(MediaError):
        probe(str(Path("/nonexistent/video.mp4")))


def test_probe_empty_path_raises(tmp_path):
    import pytest

    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(MediaError):
        probe(str(empty))
