from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app import __version__
from app.api.dependencies import get_runtime_state
from app.runtime_state import RuntimeState

router = APIRouter()


@router.get("/healthz")
def healthz(runtime_state: RuntimeState = Depends(get_runtime_state)) -> dict[str, object]:
    return {
        "ok": True,
        "service": "telegram-topic-summary-bot",
        "started_at": runtime_state.started_at.isoformat(),
        "now": datetime.now(timezone.utc).isoformat(),
        "version": __version__,
    }
