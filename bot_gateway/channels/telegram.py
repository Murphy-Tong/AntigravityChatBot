import asyncio
import logging
from typing import Any

from ..core.channel import BaseChannel, MessageHandler
from ..core.types import IncomingMessage

logger = logging.getLogger(__name__)


class TelegramChannel(BaseChannel):
    """Telegram Bot adapter backed by python-telegram-bot (v20+ async)."""

    name = "telegram"
    max_message_length = 4096

    def __init__(self, bot_token: str) -> None:
        super().__init__()
        self._bot_token = bot_token
        self._app: Any = None
        self._stop_event = asyncio.Event()

    async def start(self, on_message: MessageHandler) -> None:
        from telegram import Update  # type: ignore[import-not-found]
        from telegram.ext import (  # type: ignore[import-not-found]
            Application,
            ContextTypes,
            MessageHandler as TgMessageHandler,
            filters,
        )

        async def _on_tg_message(
            update: Update, _context: ContextTypes.DEFAULT_TYPE
        ) -> None:
            if update.message is None or not update.message.text:
                return
            if update.effective_chat is None or update.effective_user is None:
                return

            incoming = IncomingMessage(
                platform=self.name,
                chat_id=str(update.effective_chat.id),
                user_id=str(update.effective_user.id),
                text=update.message.text,
                raw=update,
            )
            self._spawn_dispatch(on_message, incoming)

        self._stop_event.clear()
        self._app = Application.builder().token(self._bot_token).build()
        # Handle both normal text messages and slash commands (/help, /reset, etc.)
        self._app.add_handler(TgMessageHandler(filters.TEXT, _on_tg_message))

        logger.info("Starting Telegram channel...")
        await self._app.initialize()
        await self._app.start()
        if self._app.updater is None:
            raise RuntimeError("Telegram Application updater is unavailable.")
        await self._app.updater.start_polling(drop_pending_updates=True)

        try:
            while not self._stop_event.is_set():
                if self._app.updater and not self._app.updater.running:
                    raise RuntimeError("Telegram polling stopped unexpectedly.")
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    continue
        finally:
            await self._shutdown_app()

    async def stop(self) -> None:
        self._stop_event.set()
        await self._cancel_pending_tasks()

    async def _shutdown_app(self) -> None:
        if self._app is None:
            return
        try:
            if self._app.updater and self._app.updater.running:
                await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
        finally:
            self._app = None

    async def send_text(self, chat_id: str, text: str) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        await self._app.bot.send_message(chat_id=int(chat_id), text=text)

    async def send_typing(self, chat_id: str) -> None:
        if self._app is None:
            return
        from telegram.constants import ChatAction  # type: ignore[import-not-found]

        await self._app.bot.send_chat_action(chat_id=int(chat_id), action=ChatAction.TYPING)
