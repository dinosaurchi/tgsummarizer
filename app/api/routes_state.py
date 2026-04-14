from fastapi import APIRouter, Depends

from app.api.dependencies import get_runtime_state
from app.runtime_state import RuntimeState

router = APIRouter()


@router.get("/state")
def state(runtime_state: RuntimeState = Depends(get_runtime_state)) -> dict[str, object]:
    return {"ok": True, "runtime": runtime_state.to_dict()}
