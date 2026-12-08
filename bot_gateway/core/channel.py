import asyncio
import logging
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from .types import IncomingMessage

logger = logging.getLogger(__name__)

MessageHandler = Callable[[IncomingMessage], Awaitable[None]]


class BaseChannel(ABC):
    """Abstract base class for all chat platform adapters."""

    name: str
    max_message_length: int = 4000

    def __init__(self) -> None:
        self._pending_tasks: set[asyncio.Task[None]] = set()

    def _spawn_dispatch(self, on_message: MessageHandler, msg: IncomingMessage) -> None:
        """Schedule message handling in the background without blocking the listener."""
        task = asyncio.create_task(self._safe_dispatch(on_message, msg))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)

    async def _safe_dispatch(self, on_message: MessageHandler, msg: IncomingMessage) -> None:
        try:
            await on_message(msg)
        except Exception:
            logger.exception(
                "Unhandled error processing %s message from %s",
                self.name,
                msg.user_id,
            )

    async def _cancel_pending_tasks(self) -> None:
        for task in list(self._pending_tasks):
            task.cancel()
        if self._pending_tasks:
            await asyncio.gather(*self._pending_tasks, return_exceptions=True)

    @abstractmethod
    async def start(self, on_message: MessageHandler) -> None:
        """Start listening for incoming messages and dispatch them to on_message."""

    @abstractmethod
    async def stop(self) -> None:
        """Gracefully stop the channel listener and release resources."""

    @abstractmethod
    async def send_text(self, chat_id: str, text: str) -> None:
        """Send a plain text message to the specified chat."""

    async def send_typing(self, chat_id: str) -> None:
        """Optional hook to indicate the bot is processing a response."""
        return None
