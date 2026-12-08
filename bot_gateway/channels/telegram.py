import asyncio
import logging
import mimetypes
import re
import uuid
from pathlib import Path
from typing import Any

from ..core.channel import BaseChannel, MessageHandler
from ..core.formatter import markdown_to_telegram_html
from ..core.types import Attachment, AttachmentKind, IncomingMessage

logger = logging.getLogger(__name__)

TELEGRAM_COMMANDS: tuple[tuple[str, str], ...] = (
    ("new", "新建对话并清空当前上下文"),
    ("stop", "中断当前正在执行的任务"),
    ("model", "查看或切换模型"),
    ("mode", "查看或切换权限模式 (ro/rw)"),
    ("ws", "查看或切换工作区目录"),
    ("status", "查看当前会话状态"),
    ("id", "查看当前 user_id 与 chat_id"),
    ("help", "查看帮助与可用命令"),
)


def parse_tg_chat_target(chat_id: str) -> tuple[int, int | None]:
    """Parse internal chat_id ('<chat_id>' or '<chat_id>:<thread_id>') into Telegram IDs."""
    if ":" in chat_id:
        raw_chat, raw_thread = chat_id.split(":", maxsplit=1)
        return int(raw_chat), int(raw_thread)
    return int(chat_id), None


def format_tg_chat_id(chat_id: int, thread_id: int | None = None) -> str:
    """Format Telegram chat_id and optional forum topic thread_id into a session key."""
    if thread_id is not None:
        return f"{chat_id}:{thread_id}"
    return str(chat_id)


def extract_group_prompt(
    text: str,
    chat_type: str,
    bot_id: int | None,
    bot_username: str | None,
    reply_from_user_id: int | None = None,
) -> tuple[bool, str]:
    """Decide whether a Telegram message should trigger the bot and strip @bot mentions."""
    if chat_type == "private":
        return True, text

    stripped = text.strip()
    if stripped.startswith("/"):
        return True, text

    if reply_from_user_id is not None and bot_id is not None and reply_from_user_id == bot_id:
        return True, text

    if bot_username:
        mention_re = re.compile(rf"@{re.escape(bot_username)}\b", re.IGNORECASE)
        if mention_re.search(text):
            cleaned = mention_re.sub("", text).strip()
            return True, cleaned

    return False, text


class TelegramChannel(BaseChannel):
    """Telegram Bot adapter with native commands, inline buttons, groups, and media."""

    name = "telegram"
    max_message_length = 4096
    supports_streaming_edit = True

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
        self._bot_id: int | None = None
        self._bot_username: str | None = None
        self._callback_cache: dict[str, str] = {}
        self._callback_seq = 0

    async def _download_tg_attachments(
        self, message: Any, chat_id: str
    ) -> tuple[Attachment, ...]:
        items: list[Attachment] = []
        safe_dir_name = chat_id.replace(":", "_")
        target_dir = self._attachments_dir / safe_dir_name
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

        if getattr(message, "animation", None):
            anim = message.animation
            fname = anim.file_name or "animation.mp4"
            await _save(anim.file_id, AttachmentKind.VIDEO, fname, anim.mime_type or "video/mp4")

        if getattr(message, "audio", None):
            aud = message.audio
            fname = aud.file_name or "audio.mp3"
            await _save(aud.file_id, AttachmentKind.AUDIO, fname, aud.mime_type or "audio/mpeg")

        if getattr(message, "voice", None):
            voice = message.voice
            await _save(voice.file_id, AttachmentKind.AUDIO, "voice.ogg", voice.mime_type or "audio/ogg")

        return tuple(items)

    async def start(self, on_message: MessageHandler) -> None:
        from telegram import BotCommand, Update  # type: ignore[import-not-found]
        from telegram.ext import (  # type: ignore[import-not-found]
            Application,
            CallbackQueryHandler,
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

            raw_text = update.message.text or update.message.caption or ""
            reply_msg = update.message.reply_to_message
            reply_uid = (
                reply_msg.from_user.id
                if reply_msg is not None and reply_msg.from_user is not None
                else None
            )
            should_handle, cleaned_text = extract_group_prompt(
                raw_text,
                chat_type=str(update.effective_chat.type),
                bot_id=self._bot_id,
                bot_username=self._bot_username,
                reply_from_user_id=reply_uid,
            )
            if not should_handle:
                return

            thread_id = getattr(update.message, "message_thread_id", None)
            chat_id = format_tg_chat_id(update.effective_chat.id, thread_id)
            user_id = str(update.effective_user.id)
            attachments = await self._download_tg_attachments(update.message, chat_id)

            if not cleaned_text and not attachments:
                return

            incoming = IncomingMessage(
                platform=self.name,
                chat_id=chat_id,
                user_id=user_id,
                text=cleaned_text,
                attachments=attachments,
                raw=update,
            )
            self._spawn_dispatch(on_message, incoming)

        async def _on_tg_callback(
            update: Update, _context: ContextTypes.DEFAULT_TYPE
        ) -> None:
            query = update.callback_query
            if query is None or query.data is None or query.from_user is None:
                return
            await query.answer()

            payload = self._callback_cache.get(query.data, query.data)
            msg_obj = query.message
            if msg_obj is None:
                return
            thread_id = getattr(msg_obj, "message_thread_id", None)
            chat_id = format_tg_chat_id(msg_obj.chat.id, thread_id)
            user_id = str(query.from_user.id)

            incoming = IncomingMessage(
                platform=self.name,
                chat_id=chat_id,
                user_id=user_id,
                text=payload,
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
            | filters.ANIMATION
            | filters.AUDIO
            | filters.VOICE
        )
        self._app.add_handler(TgMessageHandler(media_filters, _on_tg_message))
        self._app.add_handler(CallbackQueryHandler(_on_tg_callback))

        logger.info("Starting Telegram channel...")
        await self._app.initialize()
        me = await self._app.bot.get_me()
        self._bot_id = me.id
        self._bot_username = me.username
        logger.info("Telegram Bot connected as @%s (id=%s)", self._bot_username, self._bot_id)

        try:
            await self._app.bot.set_my_commands(
                [BotCommand(cmd, desc) for cmd, desc in TELEGRAM_COMMANDS]
            )
        except Exception:
            logger.warning("Failed to register Telegram bot command menu", exc_info=True)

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

    def _encode_callback_data(self, payload: str) -> str:
        if len(payload.encode("utf-8")) <= 64:
            return payload
        self._callback_seq += 1
        key = f"cb:{self._callback_seq}"
        self._callback_cache[key] = payload
        if len(self._callback_cache) > 500:
            oldest = next(iter(self._callback_cache))
            self._callback_cache.pop(oldest, None)
        return key

    def _thread_kwargs(self, thread_id: int | None) -> dict[str, Any]:
        return {"message_thread_id": thread_id} if thread_id is not None else {}

    async def send_text(self, chat_id: str, text: str) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        target_chat, thread_id = parse_tg_chat_target(chat_id)
        await self._app.bot.send_message(
            chat_id=target_chat,
            text=text,
            **self._thread_kwargs(thread_id),
        )

    async def send_rich_text(self, chat_id: str, markdown_text: str) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        from telegram.constants import ParseMode  # type: ignore[import-not-found]

        target_chat, thread_id = parse_tg_chat_target(chat_id)
        html_body = markdown_to_telegram_html(markdown_text)
        try:
            await self._app.bot.send_message(
                chat_id=target_chat,
                text=html_body,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
                **self._thread_kwargs(thread_id),
            )
        except Exception:
            logger.warning("Telegram HTML parse failed; falling back to plain text.")
            await self.send_text(chat_id, markdown_text)

    async def send_options(
        self,
        chat_id: str,
        text: str,
        options: list[tuple[str, str]],
    ) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        if not options:
            await self.send_rich_text(chat_id, text)
            return

        from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore[import-not-found]

        target_chat, thread_id = parse_tg_chat_target(chat_id)
        rows: list[list[InlineKeyboardButton]] = []
        current_row: list[InlineKeyboardButton] = []

        for label, payload in options:
            btn = InlineKeyboardButton(
                text=label,
                callback_data=self._encode_callback_data(payload),
            )
            if len(label) > 16:
                if current_row:
                    rows.append(current_row)
                    current_row = []
                rows.append([btn])
            else:
                current_row.append(btn)
                if len(current_row) == 2:
                    rows.append(current_row)
                    current_row = []
        if current_row:
            rows.append(current_row)

        await self._app.bot.send_message(
            chat_id=target_chat,
            text=text,
            reply_markup=InlineKeyboardMarkup(rows),
            **self._thread_kwargs(thread_id),
        )

    async def send_attachment(
        self, chat_id: str, attachment: Attachment, caption: str = ""
    ) -> None:
        if self._app is None:
            raise RuntimeError("Telegram application is not running.")
        target_chat, thread_id = parse_tg_chat_target(chat_id)
        caption_arg = caption[:1024] if caption else None
        extra = self._thread_kwargs(thread_id)

        with attachment.path.open("rb") as fh:
            if attachment.kind == AttachmentKind.IMAGE:
                await self._app.bot.send_photo(
                    chat_id=target_chat, photo=fh, caption=caption_arg, **extra
                )
            elif attachment.kind == AttachmentKind.VIDEO:
                await self._app.bot.send_video(
                    chat_id=target_chat, video=fh, caption=caption_arg, **extra
                )
            elif attachment.kind == AttachmentKind.AUDIO:
                await self._app.bot.send_audio(
                    chat_id=target_chat, audio=fh, caption=caption_arg, **extra
                )
            else:
                await self._app.bot.send_document(
                    chat_id=target_chat,
                    document=fh,
                    filename=attachment.filename,
                    caption=caption_arg,
                    **extra,
                )

    async def send_typing(self, chat_id: str) -> None:
        if self._app is None:
            return
        from telegram.constants import ChatAction  # type: ignore[import-not-found]

        target_chat, thread_id = parse_tg_chat_target(chat_id)
        await self._app.bot.send_chat_action(
            chat_id=target_chat,
            action=ChatAction.TYPING,
            **self._thread_kwargs(thread_id),
        )

    async def send_placeholder(self, chat_id: str, text: str) -> str | None:
        if self._app is None:
            return None
        target_chat, thread_id = parse_tg_chat_target(chat_id)
        sent = await self._app.bot.send_message(
            chat_id=target_chat,
            text=text,
            **self._thread_kwargs(thread_id),
        )
        return str(sent.message_id)

    async def edit_rich_text(
        self, chat_id: str, message_id: str, markdown_text: str
    ) -> None:
        if self._app is None:
            return
        from telegram.constants import ParseMode  # type: ignore[import-not-found]

        target_chat, _ = parse_tg_chat_target(chat_id)
        html_body = markdown_to_telegram_html(markdown_text)
        try:
            await self._app.bot.edit_message_text(
                chat_id=target_chat,
                message_id=int(message_id),
                text=html_body,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except Exception as exc:
            if "message is not modified" in str(exc).lower():
                return
            try:
                await self._app.bot.edit_message_text(
                    chat_id=target_chat,
                    message_id=int(message_id),
                    text=markdown_text,
                )
            except Exception as exc2:
                if "message is not modified" not in str(exc2).lower():
                    logger.debug("Telegram edit_rich_text failed: %s", exc2)
