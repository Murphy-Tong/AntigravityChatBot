import asyncio
import logging
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from ..core.channel import BaseChannel, MessageHandler
from ..core.formatter import markdown_to_telegram_html
from ..core.types import Attachment, AttachmentKind, IncomingMessage

logger = logging.getLogger(__name__)


class TelegramChannel(BaseChannel):
    """Telegram Bot adapter backed by python-telegram-bot (v20+ async)."""

    name = "telegram"
    max_message_length = 4096

    def __init__(
        self,
        bot_token: str,
        attachments_dir: Path = Path("bot_gateway/data/attachments/telegram"),
    ) -> None:
        super().__init__()
        self._bot_token = bot_token
        self._attachments_dir = attachments_dir
        self._app: Any = None
        self._stop_event = asyncio.Event()

    async def _download_tg_attachments(
        self, message: Any, chat_id: str
    ) -> tuple[Attachment, ...]:
        items: list[Attachment] = []
        target_dir = self._attachments_dir / chat_id
        target_dir.mkdir(parents=True, exist_ok=True)

        async def _save(
            file_id: str,
            kind: AttachmentKind,
            filename: str,
            mime_type: str,
        ) -> None:
            tg_file = await self._app.bot.get_file(file_id)
            safe_name = f"{uuid.uuid4().hex[:8]}_{Path(filename).name}"
            local_path = target_dir / safe_name
            await tg_file.download_to_drive(custom_path=local_path)
            items.append(
                Attachment(
                    kind=kind,
                    path=local_path.resolve(),
                    filename=filename,
                    mime_type=mime_type,
                )
            )

        if getattr(message, "photo", None):
            photo = message.photo[-1]
            await _save(photo.file_id, AttachmentKind.IMAGE, "photo.jpg", "image/jpeg")

        if getattr(message, "document", None):
            doc = message.document
            fname = doc.file_name or "document.bin"
            mime = doc.mime_type or mimetypes.guess_type(fname)[0] or "application/octet-stream"
            kind = AttachmentKind.IMAGE if mime.startswith("image/") else AttachmentKind.FILE
            await _save(doc.file_id, kind, fname, mime)

        if getattr(message, "video", None):
            vid = message.video
            fname = vid.file_name or "video.mp4"
            await _save(vid.file_id, AttachmentKind.VIDEO, fname, vid.mime_type or "video/mp4")

        if getattr(message, "voice", None):
            voice = message.voice
            await _save(voice.file_id, AttachmentKind.AUDIO, "voice.ogg", voice.mime_type or "audio/ogg")

        return tuple(items)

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
            if update.message is None:
                return
            if update.effective_chat is None or update.effective_user is None:
                return

            chat_id = str(update.effective_chat.id)
            user_id = str(update.effective_user.id)
            text = update.message.text or update.message.caption or ""
            attachments = await self._download_tg_attachments(update.message, chat_id)

            if not text and not attachments:
                return

            incoming = IncomingMessage(
                platform=self.name,
                chat_id=chat_id,
                user_id=user_id,
                text=text,
                attachments=attachments,
                raw=update,
            )
            self._spawn_dispatch(on_message, incoming)

        self._stop_event.clear()
        self._app = Application.builder().token(self._bot_token).build()
        media_filters = (
            filters.TEXT
            | filters.PHOTO
            | filters.Document.ALL
            | filters.VIDEO
            | filters.VOICE
        )
        self._app.add_handler(TgMessageHandler(media_filters, _on_tg_message))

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

    async def send_rich_text(self, chat_id: str, markdown_text: str) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        from telegram.constants import ParseMode  # type: ignore[import-not-found]

        html_body = markdown_to_telegram_html(markdown_text)
        try:
            await self._app.bot.send_message(
                chat_id=int(chat_id),
                text=html_body,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except Exception:
            # Fallback to plain text if Telegram rejects malformed HTML tags
            logger.warning("Telegram HTML parse failed; falling back to plain text.")
            await self.send_text(chat_id, markdown_text)

    async def send_attachment(
        self, chat_id: str, attachment: Attachment, caption: str = ""
    ) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        target_chat = int(chat_id)
        caption_arg = caption[:1024] if caption else None

        with attachment.path.open("rb") as fh:
            if attachment.kind == AttachmentKind.IMAGE:
                await self._app.bot.send_photo(
                    chat_id=target_chat, photo=fh, caption=caption_arg
                )
            elif attachment.kind == AttachmentKind.VIDEO:
                await self._app.bot.send_video(
                    chat_id=target_chat, video=fh, caption=caption_arg
                )
            elif attachment.kind == AttachmentKind.AUDIO:
                await self._app.bot.send_audio(
                    chat_id=target_chat, audio=fh, caption=caption_arg
                )
            else:
                await self._app.bot.send_document(
                    chat_id=target_chat,
                    document=fh,
                    filename=attachment.filename,
                    caption=caption_arg,
                )

    async def send_typing(self, chat_id: str) -> None:
        if self._app is None:
            return
        from telegram.constants import ChatAction  # type: ignore[import-not-found]

        await self._app.bot.send_chat_action(chat_id=int(chat_id), action=ChatAction.TYPING)
