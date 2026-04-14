"""OpenCode preflight checks for the Telegram Topic Summary Bot."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings


@dataclass
class OpenCodePreflightResult:
    """Result of an OpenCode preflight check."""

    ok: bool
    binary_available: bool
    config_valid: bool
    detail: str


async def opencode_preflight(settings: Settings) -> OpenCodePreflightResult:
    """Check if OpenCode binary is available and config is valid.

    Args:
        settings: Application settings with OpenCode configuration.

    Returns:
        OpenCodePreflightResult with availability and validity information.
    """
    binary = settings.opencode_bin
    binary_available = shutil.which(binary) is not None

    if not binary_available:
        return OpenCodePreflightResult(
            ok=False,
            binary_available=False,
            config_valid=False,
            detail=f"{binary} binary not found in PATH",
        )

    config_dir = Path(settings.opencode_config_dir)
    config_valid = config_dir.exists()

    if not config_valid:
        return OpenCodePreflightResult(
            ok=False,
            binary_available=True,
            config_valid=False,
            detail=f"config directory not found: {config_dir}",
        )

    return OpenCodePreflightResult(
        ok=True,
        binary_available=True,
        config_valid=True,
        detail="ready",
    )
