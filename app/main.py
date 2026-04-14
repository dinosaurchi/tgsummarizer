from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.routes_checks import router as checks_router
from app.api.routes_health import router as health_router
from app.api.routes_state import router as state_router
from app.config import get_settings
from app.db.session import SessionLocal, check_database_connectivity
from app.logging import configure_logging
from app.runtime_state import RuntimeState

settings = get_settings()
configure_logging(settings.log_level)
runtime_state = RuntimeState()


@asynccontextmanager
async def lifespan(_: FastAPI):
    check_database_connectivity(SessionLocal)
    yield


app = FastAPI(title="Telegram Topic Summary Bot", version=__version__, lifespan=lifespan)
app.state.runtime_state = runtime_state
app.state.settings = settings

app.include_router(health_router)
app.include_router(state_router)
app.include_router(checks_router)
