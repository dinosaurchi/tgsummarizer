from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_runtime_state, get_settings_from_request
from app.config import Settings
from app.db.session import SessionLocal, check_database_connectivity
from app.runtime_state import RuntimeState
from app.telegram.credential_check import check_telegram_credentials

router = APIRouter()


@router.get("/readyz")
def readyz(
    settings: Settings = Depends(get_settings_from_request),
    runtime_state: RuntimeState = Depends(get_runtime_state),
) -> dict[str, object]:
    db_ok = check_database_connectivity(SessionLocal)
    telegram_ok = False
    telegram_error = None
    try:
        check_telegram_credentials(settings)
        telegram_ok = True
        runtime_state.last_telegram_error = None
    except Exception as exc:  # pragma: no cover - exercised through unit tests in the checker
        telegram_error = str(exc)
        runtime_state.last_telegram_error = telegram_error

    return {
        "ok": db_ok and telegram_ok,
        "checks": {
            "database": {"ok": db_ok},
            "telegram": {"ok": telegram_ok, "error": telegram_error},
        },
    }


@router.get("/checks/telegram")
def telegram_check(settings: Settings = Depends(get_settings_from_request)) -> dict[str, object]:
    result = check_telegram_credentials(settings)
    return {"ok": True, **result}


@router.get("/checks/opencode")
def opencode_check() -> dict[str, object]:
    return {
        "ok": False,
        "implemented": False,
        "message": "OpenCode preflight will be implemented in later passes.",
    }
