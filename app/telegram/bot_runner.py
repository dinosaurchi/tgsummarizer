"""Telegram bot runner — manages the long-polling lifecycle."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from telegram.ext import Application, ApplicationBuilder

from app.config import Settings
from app.runtime_state import RuntimeState
from app.telegram.reply_sender import ReplySender
from app.telegram.update_router import UpdateRouter

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


class BotRunner:
    """Manages the Telegram bot application lifecycle.

    Creates a Telegram Application, registers the update router as a handler,
    and provides start/stop methods for long polling.
    Supports graceful shutdown on SIGINT/SIGTERM.
    """

    def __init__(
        self,
        settings: Settings,
        update_router: UpdateRouter | None,
        runtime_state: RuntimeState | None = None,
    ) -> None:
        self.settings = settings
        self.update_router = update_router
        self._runtime_state = runtime_state
        self.application: Application | None = None
        self.bot_username: str | None = None
        self._shutdown_requested = False

    @property
    def _bot(self):
        """Expose the Telegram bot after application is initialized."""
        if self.application is None:
            raise RuntimeError("Bot not available before start() is called")
        return self.application.bot

    def _build_application(self) -> Application:
        """Build and configure the Telegram Application."""
        return ApplicationBuilder().token(self.settings.telegram_bot_token).build()

    async def start(self) -> None:
        """Start the Telegram bot with long polling.

        Initializes the application, registers handlers, resolves bot username,
        and begins polling. Sets up signal handlers for graceful shutdown.
        """
        self.application = self._build_application()

        # Register the update router to handle all incoming updates.
        # Uses a dynamic dispatch so update_router can be wired up after start().
        from telegram import Update
        from telegram.ext import TypeHandler

        async def _dispatch(update: Update, context) -> None:
            if self.update_router is not None:
                await self.update_router.handle_update(update, context)

        self.application.add_handler(TypeHandler(Update, _dispatch))

        # Register error handler for unhandled exceptions in the polling loop
        self.application.add_error_handler(self._error_handler)

        await self.application.initialize()

        # Resolve bot username via getMe and configure the update router
        try:
            me = await self.application.bot.get_me()
            if me.username:
                self.bot_username = me.username
                reply_sender = ReplySender(self.application.bot)
                if self.update_router is not None:
                    self.update_router.set_bot_username(self.bot_username, reply_sender)
                logger.info("Resolved bot username: @%s", self.bot_username)
            if self._runtime_state is not None:
                self._runtime_state.bot_username = getattr(me, "username", None)
                self._runtime_state.bot_id = getattr(me, "id", None)
        except Exception:
            logger.warning("Failed to resolve bot username via getMe", exc_info=True)

        await self.application.start()
        await self.application.updater.start_polling(drop_pending_updates=False)

        if self._runtime_state is not None:
            self._runtime_state.polling_active = True

        logger.info("Telegram bot polling started")

    async def stop(self) -> None:
        """Gracefully stop the Telegram bot.

        Stops polling, shuts down the application, and cleans up resources.
        """
        if self._shutdown_requested:
            return
        self._shutdown_requested = True

        if self._runtime_state is not None:
            self._runtime_state.polling_active = False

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

    async def _error_handler(self, update, context) -> None:
        """Handle unhandled exceptions in the polling loop.

        Logs the error with full traceback for debugging.
        """
        logger.error(
            "Unhandled exception in Telegram update handler: %s",
            context.error,
            exc_info=context.error.__traceback__ if context.error else None,
            extra={
                "update_id": getattr(update, "update_id", None) if update else None,
            },
        )
