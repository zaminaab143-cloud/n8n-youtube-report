"""Centralized error types for YouTube Studio Core."""

from __future__ import annotations


class YtscError(Exception):
    """Base class for all YouTube Studio Core errors."""


class ConfigError(YtscError):
    """Raised when configuration is missing or invalid."""


class MediaError(YtscError):
    """Raised when a media file cannot be read or is invalid."""


class FFmpegError(YtscError):
    """Raised when an FFmpeg invocation fails."""

    def __init__(self, message: str, returncode: int | None = None, stderr: str | None = None):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class TranscriptionError(YtscError):
    """Raised when transcription fails."""


class SubtitleError(YtscError):
    """Raised when subtitle parsing/rendering fails."""


class MetadataError(YtscError):
    """Raised when metadata generation fails."""


class QueueError(YtscError):
    """Raised on invalid production-queue operations."""


class YouTubeAuthError(YtscError):
    """Raised on YouTube authentication problems."""


class YouTubeUploadError(YtscError):
    """Raised on YouTube upload/schedule problems."""
