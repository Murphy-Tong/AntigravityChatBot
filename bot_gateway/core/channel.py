import asyncio
import logging
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from .formatter import markdown_to_plain_pretty
from .types import Attachment, IncomingMessage

logger = logging.getLogger(__name__)

MessageHandler = Callable[[IncomingMessage], Awaitable[None]]


class BaseChannel(ABC):
    """Abstract base class for all chat platform adapters."""

    name: str
    max_message_length: int = 4000
    supports_streaming_edit: bool = False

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

    async def send_rich_text(self, chat_id: str, markdown_text: str) -> None:
        """Send Markdown-formatted text; subclasses may render native rich text."""
        await self.send_text(chat_id, markdown_to_plain_pretty(markdown_text))

    async def send_options(
        self,
        chat_id: str,
        text: str,
        options: list[tuple[str, str]],
    ) -> None:
        """Send an interactive option menu (label, command_payload)."""
        if not options:
            await self.send_rich_text(chat_id, text)
            return
        lines = [text, ""]
        for label, payload in options:
            lines.append(f"- {label}：`{payload}`")
        await self.send_rich_text(chat_id, "\n".join(lines))

    async def send_attachment(
        self, chat_id: str, attachment: Attachment, caption: str = ""
    ) -> None:
        """Send an image or file attachment; subclasses should override with native upload."""
        notice = f"[附件: {attachment.filename}]"
        if caption:
            notice = f"{caption}\n{notice}"
        await self.send_text(chat_id, notice)

    async def send_typing(self, chat_id: str) -> None:
        """Optional hook to indicate the bot is processing a response."""
        return None

    async def send_placeholder(self, chat_id: str, text: str) -> str | None:
        """Send an initial placeholder message and return its message_id if editable."""
        return None

    async def edit_rich_text(
        self, chat_id: str, message_id: str, markdown_text: str
    ) -> None:
        """Update an existing message with new Markdown content."""
        return None
