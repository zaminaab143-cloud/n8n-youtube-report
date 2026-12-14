"""Tests: cutting clips."""

from pathlib import Path

from ytsc.errors import MediaError
from ytsc.video.cut import cut_segment
from ytsc.video.probe import probe


def test_cut_segment_stream_copy(sample_video, tmp_path):
    out = tmp_path / "cut.mp4"
    cut_segment(str(sample_video), str(out), 1.0, 4.0, reencode=False)
    assert out.exists() and out.stat().st_size > 0
    info = probe(str(out))
    assert 2.5 <= info.duration <= 3.5


def test_cut_segment_reencode(sample_video, tmp_path):
    out = tmp_path / "cut2.mp4"
    cut_segment(str(sample_video), str(out), 2.0, 6.0, reencode=True)
    assert out.exists()
    info = probe(str(out))
    assert 3.5 <= info.duration <= 4.5


def test_cut_invalid_range(sample_video, tmp_path):
    import pytest

    with pytest.raises(MediaError):
        cut_segment(str(sample_video), str(tmp_path / "x.mp4"), 9.0, 1.0)
