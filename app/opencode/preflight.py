from pathlib import Path

from app.config import Settings


def check_opencode_prerequisites(settings: Settings) -> dict[str, object]:
    return {
        "bin": settings.opencode_bin,
        "config_dir_exists": Path(settings.opencode_config_dir).exists(),
        "workspace_dir": settings.opencode_workspace_dir,
        "implemented": False,
    }
