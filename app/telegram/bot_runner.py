"""Telegram bot runner — manages the long-polling lifecycle."""

from __future__ import annotations

import logging

from telegram.ext import Application, ApplicationBuilder

from app.config import Settings
from app.telegram.update_router import UpdateRouter

logger = logging.getLogger(__name__)


class BotRunner:
    """Manages the Telegram bot application lifecycle.

    Creates a Telegram Application, registers the update router as a handler,
    and provides start/stop methods for long polling.
    """

    def __init__(self, settings: Settings, update_router: UpdateRouter) -> None:
        self.settings = settings
        self.update_router = update_router
        self.application: Application | None = None

    def _build_application(self) -> Application:
        """Build and configure the Telegram Application."""
        return ApplicationBuilder().token(self.settings.telegram_bot_token).build()

    async def start(self) -> None:
        """Start the Telegram bot with long polling.

        Initializes the application, registers handlers, and begins polling.
        """
        self.application = self._build_application()

        # Register the update router to handle all incoming updates
        from telegram import Update
        from telegram.ext import TypeHandler

        self.application.add_handler(TypeHandler(Update, self.update_router.handle_update))

        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling(drop_pending_updates=True)

        logger.info("Telegram bot polling started")

    async def stop(self) -> None:
        """Gracefully stop the Telegram bot."""
        if self.application is None:
            return

        logger.info("Stopping Telegram bot...")
        try:
            if self.application.updater:
                await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
        except Exception:
            logger.exception("Error during bot shutdown")
        finally:
            self.application = None
            logger.info("Telegram bot stopped")
