"""OpenCode preflight checks for the Telegram Topic Summary Bot."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.opencode.errors import OpenCodeBinaryNotFoundError, OpenCodeConfigError
from app.opencode.runner import OpenCodeRunner


@dataclass
class OpenCodePreflightResult:
    """Result of an OpenCode preflight check."""

    ok: bool
    binary_available: bool
    config_valid: bool
    detail: str


async def opencode_preflight(settings: Settings) -> OpenCodePreflightResult:
    """Check if OpenCode is available and configured.

    Uses OpenCodeRunner.validate() for the actual checks.

    Args:
        settings: Application settings with OpenCode configuration.

    Returns:
        OpenCodePreflightResult with availability and validity information.
    """
    runner = OpenCodeRunner(settings)
    try:
        await runner.validate()
        return OpenCodePreflightResult(
            ok=True,
            binary_available=True,
            config_valid=True,
            detail="OpenCode is ready",
        )
    except OpenCodeBinaryNotFoundError as e:
        return OpenCodePreflightResult(
            ok=False,
            binary_available=False,
            config_valid=False,
            detail=str(e),
        )
    except OpenCodeConfigError as e:
        return OpenCodePreflightResult(
            ok=False,
            binary_available=True,
            config_valid=False,
            detail=str(e),
        )
