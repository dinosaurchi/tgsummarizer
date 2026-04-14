"""Tests for the OpenCode runner."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.opencode.errors import (
    OpenCodeBinaryNotFoundError,
    OpenCodeConfigError,
    OpenCodeExecutionError,
    OpenCodeTimeoutError,
)
from app.opencode.runner import OpenCodeRunner


def _make_settings(**overrides):
    """Create a mock settings object with OpenCode config."""
    defaults = {
        "opencode_bin": "opencode",
        "opencode_config_dir": "/tmp/test-opencode-config",
        "opencode_default_model": "test-model",
        "opencode_default_agent": None,
        "opencode_workspace_dir": "/tmp/test-opencode-workspace",
    }
    defaults.update(overrides)
    settings = MagicMock()
    for key, value in defaults.items():
        setattr(settings, key, value)
    return settings


class TestOpenCodeRunnerValidate:
    """Tests for OpenCodeRunner.validate()."""

    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_validate_success(self, mock_path_cls, mock_which):
        """Test validate succeeds when binary found and config exists."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_workspace_dir = MagicMock()
        mock_path_cls.side_effect = lambda p: (
            mock_config_dir if "config" in str(p) else mock_workspace_dir
        )

        runner = OpenCodeRunner(_make_settings())
        await runner.validate()
        assert runner._validated is True

    @patch("app.opencode.runner.shutil.which", return_value=None)
    async def test_validate_binary_not_found(self, mock_which):
        """Test validate raises OpenCodeBinaryNotFoundError."""
        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(OpenCodeBinaryNotFoundError, match="not found in PATH"):
            await runner.validate()

    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_validate_config_dir_missing(self, mock_path_cls, mock_which):
        """Test validate raises OpenCodeConfigError when config dir missing."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = False
        mock_path_cls.return_value = mock_config_dir

        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(OpenCodeConfigError, match="does not exist"):
            await runner.validate()

    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_validate_creates_workspace_dir(self, mock_path_cls, mock_which):
        """Test validate creates workspace directory."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_workspace_dir = MagicMock()
        call_count = [0]

        def path_side_effect(p):
            call_count[0] += 1
            if call_count[0] == 1:
                return mock_config_dir
            return mock_workspace_dir

        mock_path_cls.side_effect = path_side_effect

        runner = OpenCodeRunner(_make_settings())
        await runner.validate()
        mock_workspace_dir.mkdir.assert_called_once_with(parents=True, exist_ok=True)


class TestOpenCodeRunnerRun:
    """Tests for OpenCodeRunner.run()."""

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_success(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run returns stdout on success."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        mock_proc = AsyncMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b'{"text": "hello"}', b""))
        mock_subprocess.return_value = mock_proc

        runner = OpenCodeRunner(_make_settings())
        result = await runner.run("test prompt")
        assert result == '{"text": "hello"}'

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_nonzero_exit(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run raises OpenCodeExecutionError on non-zero exit."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        mock_proc = AsyncMock()
        mock_proc.returncode = 1
        mock_proc.communicate = AsyncMock(return_value=(b"", b"error output"))
        mock_proc.kill = MagicMock()
        mock_subprocess.return_value = mock_proc

        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(OpenCodeExecutionError) as exc_info:
            await runner.run("test prompt")
        assert exc_info.value.return_code == 1
        assert exc_info.value.stderr == "error output"

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_rate_limit_error(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run surfaces provider rate limit errors clearly."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        mock_proc = AsyncMock()
        mock_proc.returncode = 1
        mock_proc.communicate = AsyncMock(
            return_value=(b"", b"FreeUsageLimitError: Rate limit exceeded")
        )
        mock_proc.kill = MagicMock()
        mock_subprocess.return_value = mock_proc

        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(
            OpenCodeExecutionError, match="provider rate limit exceeded"
        ) as exc_info:
            await runner.run("test prompt")
        assert exc_info.value.return_code == 1
        assert "Rate limit exceeded" in exc_info.value.stderr

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_timeout(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run raises OpenCodeTimeoutError on timeout."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        mock_proc = AsyncMock()
        mock_proc.kill = MagicMock()

        async def communicate_slow():
            await asyncio.sleep(10)
            return (b"", b"")

        mock_proc.communicate = communicate_slow
        mock_subprocess.return_value = mock_proc

        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(OpenCodeTimeoutError, match="timed out"):
            await runner.run("test prompt", timeout=1)

    @patch("app.opencode.runner.asyncio.create_subprocess_exec", side_effect=FileNotFoundError)
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_binary_not_found_at_exec(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run raises OpenCodeBinaryNotFoundError if binary disappears."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        runner = OpenCodeRunner(_make_settings())
        with pytest.raises(OpenCodeBinaryNotFoundError):
            await runner.run("test prompt")

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    async def test_run_auto_validates_if_not_pre_validated(self, mock_subprocess):
        """Test run calls validate automatically if not pre-validated."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_workspace_dir = MagicMock()

        call_count = [0]

        def path_side_effect(p):
            call_count[0] += 1
            if call_count[0] == 1:
                return mock_config_dir
            return mock_workspace_dir

        with (
            patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode"),
            patch("app.opencode.runner.Path", side_effect=path_side_effect),
        ):
            mock_proc = AsyncMock()
            mock_proc.returncode = 0
            mock_proc.communicate = AsyncMock(return_value=(b"result", b""))
            mock_subprocess.return_value = mock_proc

            runner = OpenCodeRunner(_make_settings())
            assert runner._validated is False
            result = await runner.run("test prompt")
            assert result == "result"
            assert runner._validated is True

    @patch("app.opencode.runner.asyncio.create_subprocess_exec")
    @patch("app.opencode.runner.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.runner.Path")
    async def test_run_includes_agent_when_set(self, mock_path_cls, mock_which, mock_subprocess):
        """Test run includes --agent flag when agent is configured."""
        mock_config_dir = MagicMock()
        mock_config_dir.exists.return_value = True
        mock_path_cls.return_value = mock_config_dir

        mock_proc = AsyncMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b"result", b""))
        mock_subprocess.return_value = mock_proc

        runner = OpenCodeRunner(_make_settings(opencode_default_agent="my-agent"))
        await runner.run("test prompt")

        call_args = mock_subprocess.call_args[0]
        assert "--agent" in call_args
        idx = call_args.index("--agent")
        assert call_args[idx + 1] == "my-agent"
