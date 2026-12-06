"""Errors raised while loading project configuration."""

from __future__ import annotations

from pathlib import Path


class ConfigLoadError(Exception):
    """Raised when a config file cannot be loaded or parsed.

    Attributes:
        config_file: Path to the file that failed to load.
        reason: Human-readable explanation of the failure.
    """

    def __init__(self, config_file: Path, reason: str) -> None:
        self.config_file = config_file
        self.reason = reason
        super().__init__(f"Failed to load config from {config_file}: {reason}")


__all__ = ["ConfigLoadError"]
