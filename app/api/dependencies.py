from fastapi import Request

from app.config import Settings
from app.runtime_state import RuntimeState


def get_runtime_state(request: Request) -> RuntimeState:
    return request.app.state.runtime_state  # type: ignore[no-any-return]


def get_settings_from_request(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]
