"""Process entrypoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app import __version__
from app.api.routes_checks import router as checks_router
from app.api.routes_health import router as health_router
from app.api.routes_state import router as state_router
from app.config import get_settings
from app.logging import configure_logging
from app.runtime_state import RuntimeState

logger = logging.getLogger(__name__)

# Load settings and configure logging
settings = get_settings()
configure_logging(settings.log_level)
runtime_state = RuntimeState()


def print_startup_banner() -> None:
    """Print startup banner with bot information."""
    # Extract database display name
    db_url = settings.database_url
    db_display = db_url.split("@")[-1] if "@" in db_url else "N/A"

    banner = f"""
╔══════════════════════════════════════════════════════════════╗
║          Telegram Topic Summary Bot v{__version__:<20s}           ║
╠══════════════════════════════════════════════════════════════╣
║  API Host:     {settings.api_host:<46s}  ║
║  API Port:     {settings.api_port:<46d}  ║
║  Timezone:     {settings.tz:<46s}  ║
║  Log Level:    {settings.log_level:<46s}  ║
║  Database:     {db_display:<46s}  ║
║  Artifacts:    {settings.artifacts_dir:<46s}  ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner, file=sys.stderr)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Application lifespan handler."""
    logger.info("Starting Telegram Topic Summary Bot...")
    print_startup_banner()
    yield
    logger.info("Shutting down...")


# Create FastAPI app
app = FastAPI(
    title="Telegram Topic Summary Bot",
    version=__version__,
    lifespan=lifespan,
)
app.state.runtime_state = runtime_state
app.state.settings = settings

# Include routers
app.include_router(health_router)
app.include_router(state_router)
app.include_router(checks_router)


def main() -> None:
    """Main entry point - start the FastAPI server."""
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
