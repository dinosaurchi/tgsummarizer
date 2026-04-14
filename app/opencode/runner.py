"""OpenCode CLI integration boundary.

All OpenCode calling logic MUST go through this module.

Confirmed invocation flags:
    opencode run --format json --model <model> --agent <agent> --dir <workspace> <prompt>
The model value comes from OPENCODE_DEFAULT_MODEL env var.
The agent value comes from OPENCODE_DEFAULT_AGENT env var.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from app.opencode.errors import (
    OpenCodeBinaryNotFoundError,
    OpenCodeConfigError,
    OpenCodeExecutionError,
    OpenCodeTimeoutError,
)


class OpenCodeRunner:
    """Single integration boundary for all OpenCode interactions.

    All OpenCode calling logic MUST go through this module.
    """

    def __init__(self, settings) -> None:
        self._settings = settings
        self._validated = False

    async def validate(self) -> None:
        """Validate that OpenCode is available and configured.

        Raises OpenCodeBinaryNotFoundError, OpenCodeConfigError.
        Called at startup.
        """
        binary = shutil.which(self._settings.OPENCODE_BIN)
        if not binary:
            raise OpenCodeBinaryNotFoundError(
                f"OpenCode binary '{self._settings.OPENCODE_BIN}' not found in PATH"
            )
        config_dir = Path(self._settings.OPENCODE_CONFIG_DIR)
        if not config_dir.exists():
            raise OpenCodeConfigError(f"OpenCode config dir '{config_dir}' does not exist")
        workspace_dir = Path(self._settings.OPENCODE_WORKSPACE_DIR)
        workspace_dir.mkdir(parents=True, exist_ok=True)
        self._validated = True

    async def run(self, prompt: str, timeout: int = 300) -> str:
        """Run OpenCode with the given prompt and return the text output.

        Raises OpenCodeError variants on failure.
        """
        if not self._validated:
            await self.validate()

        cmd = [
            self._settings.OPENCODE_BIN,
            "run",
            "--format",
            "json",
            "--model",
            self._settings.OPENCODE_DEFAULT_MODEL,
            "--dir",
            self._settings.OPENCODE_WORKSPACE_DIR,
        ]
        if self._settings.OPENCODE_DEFAULT_AGENT:
            cmd.extend(["--agent", self._settings.OPENCODE_DEFAULT_AGENT])
        cmd.append(prompt)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except FileNotFoundError:
            raise OpenCodeBinaryNotFoundError(
                f"OpenCode binary '{self._settings.OPENCODE_BIN}' not found"
            ) from None
        except TimeoutError:
            proc.kill()
            raise OpenCodeTimeoutError(f"OpenCode timed out after {timeout}s") from None

        if proc.returncode != 0:
            raise OpenCodeExecutionError(
                f"OpenCode failed with exit code {proc.returncode}",
                return_code=proc.returncode,
                stderr=stderr.decode(errors="replace"),
            )

        return stdout.decode(errors="replace")
