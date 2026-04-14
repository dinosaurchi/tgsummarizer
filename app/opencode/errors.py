"""Typed errors for the OpenCode integration boundary."""

from __future__ import annotations


class OpenCodeError(Exception):
    """Base error for OpenCode integration."""

    pass


class OpenCodeBinaryNotFoundError(OpenCodeError):
    """The opencode binary is not available."""

    pass


class OpenCodeConfigError(OpenCodeError):
    """OpenCode configuration is invalid or missing."""

    pass


class OpenCodeTimeoutError(OpenCodeError):
    """OpenCode invocation timed out."""

    pass


class OpenCodeExecutionError(OpenCodeError):
    """OpenCode process failed or returned non-zero exit code."""

    def __init__(self, message: str, return_code: int | None = None, stderr: str = "") -> None:
        self.return_code = return_code
        self.stderr = stderr
        super().__init__(message)


class OpenCodeOutputParseError(OpenCodeError):
    """OpenCode output could not be parsed."""

    def __init__(self, message: str, raw_output: str = "") -> None:
        self.raw_output = raw_output
        super().__init__(message)


class OpenCodeUnavailableError(OpenCodeError):
    """OpenCode is not available (used when summarize must fail explicitly)."""

    pass
