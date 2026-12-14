"""Shared pytest fixtures: synthetic media + isolated settings/storage."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from ytsc.config import get_settings, reset_settings
from ytsc.ffmpeg import find_ffmpeg
from ytsc.storage.db import Storage


def _make_video(path: Path, duration: float = 10.0, with_audio: bool = True) -> Path:
    """Generate a deterministic synthetic video using ffmpeg (testsrc + sine)."""
    exe = find_ffmpeg()
    cmd = [
        exe, "-y", "-f", "lavfi",
        "-i", f"testsrc=size=1280x720:rate=25:duration={duration}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
            "-c:a", "aac", "-shortest", str(path)]
    subprocess.run(cmd, capture_output=True, check=True)
    return path


def _make_tone(path: Path, duration: float = 12.0) -> Path:
    exe = find_ffmpeg()
    subprocess.run(
        [exe, "-y", "-f", "lavfi", "-i", f"sine=frequency=330:duration={duration}",
         "-c:a", "libmp3lame", str(path)],
        capture_output=True, check=True,
    )
    return path


@pytest.fixture(scope="session")
def ffmpeg_exe():
    return find_ffmpeg()


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    """Point the app at a fresh, isolated data directory."""
    home = tmp_path / "ytsc_home"
    home.mkdir()
    monkeypatch.setenv("YTSC_HOME", str(home))
    monkeypatch.setenv("YTSC_TRANSCRIBER", "mock")
    reset_settings()
    return home


@pytest.fixture
def settings(isolated_home):
    return get_settings()


@pytest.fixture
def storage(isolated_home):
    db = isolated_home / "test.db"
    s = Storage(db)
    yield s
    s.close()


@pytest.fixture
def sample_video(tmp_path, ffmpeg_exe) -> Path:
    return _make_video(tmp_path / "sample.mp4", duration=10.0)


@pytest.fixture
def sample_music(tmp_path, ffmpeg_exe) -> Path:
    return _make_tone(tmp_path / "music.mp3", duration=12.0)


@pytest.fixture
def sample_script():
    return (
        "The secret to growing fast is consistency and smart hooks.\n"
        "Most creators quit before the algorithm rewards them.\n"
        "Here is the one habit that changed everything for me."
    )
