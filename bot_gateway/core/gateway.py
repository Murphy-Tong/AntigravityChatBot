import asyncio
import contextlib
import logging
import mimetypes
import re
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from urllib.parse import unquote

from .agent_manager import (
    CLI_COMMON_MODELS,
    SDK_COMMON_MODELS,
    AgentSessionManager,
)
from .channel import BaseChannel
from .types import Attachment, AttachmentKind, IncomingMessage

logger = logging.getLogger(__name__)

CommandHandler = Callable[[BaseChannel, IncomingMessage, str], Awaitable[None]]

_LOCAL_MEDIA_LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)\s]+)\)")
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
_MAX_OUTBOUND_FILE_BYTES = 50 * 1024 * 1024


def _iter_local_media_links(
    text: str,
    search_dirs: list[str] | None = None,
) -> Iterator[tuple[Attachment, str, re.Match[str]]]:
    """Yield (attachment, label, match) for every local file link in a Markdown reply."""
    base_dirs = [Path(d).expanduser() for d in (search_dirs or [])]

    for match in _LOCAL_MEDIA_LINK_RE.finditer(text):
        label, target = match.group(1), match.group(2)
        if target.startswith(("http://", "https://")):
            continue
        raw_path = unquote(target.removeprefix("file://"))
        # `file:///D:/x.png` yields `/D:/x.png`, which Windows Path treats as drive-less.
        if re.match(r"^/[A-Za-z]:[/\\]", raw_path):
            raw_path = raw_path[1:]
        candidate = Path(raw_path).expanduser()
        path: Path | None = candidate if candidate.is_file() else None
        if path is None and not candidate.is_absolute():
            for base in base_dirs:
                joined = base / candidate
                if joined.is_file():
                    path = joined
                    break
        if path is None:
            continue
        resolved = path.resolve()
        if resolved.stat().st_size > _MAX_OUTBOUND_FILE_BYTES:
            continue

        ext = resolved.suffix.lower()
        kind = AttachmentKind.IMAGE if ext in _IMAGE_EXTS else AttachmentKind.FILE
        mime = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        yield (
            Attachment(
                kind=kind,
                path=resolved,
                filename=resolved.name,
                mime_type=mime,
            ),
            label.strip(),
            match,
        )


def extract_local_attachments(
    text: str,
    search_dirs: list[str] | None = None,
) -> list[tuple[Attachment, str]]:
    """Find local image/file links in Markdown replies so they can be sent natively."""
    found: list[tuple[Attachment, str]] = []
    seen_paths: set[Path] = set()
    for attachment, label, _match in _iter_local_media_links(text, search_dirs):
        if attachment.path in seen_paths:
            continue
        seen_paths.add(attachment.path)
        found.append((attachment, label))
    return found


def strip_delivered_media_links(
    text: str,
    delivered_paths: set[Path],
    search_dirs: list[str] | None = None,
) -> str:
    """Remove Markdown links whose files are sent as native attachments."""
    if not delivered_paths:
        return text
    parts: list[str] = []
    last = 0
    for attachment, _label, match in _iter_local_media_links(text, search_dirs):
        if attachment.path not in delivered_paths:
            continue
        parts.append(text[last : match.start()])
        last = match.end()
    if last == 0:
        return text
    parts.append(text[last:])
    cleaned = "".join(parts)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip("\n")


def split_text(text: str, max_length: int) -> list[str]:
    """Split long text into chunks within max_length, preferring newline boundaries."""
    if not text:
        return []
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_length:
        split_at = remaining.rfind("\n", 0, max_length)
        if split_at <= 0:
            split_at = max_length
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


class BotGateway:
    """Central router connecting chat channels to Antigravity Agent sessions."""

    def __init__(
        self,
        agent_manager: AgentSessionManager,
        allowed_users: dict[str, set[str]] | None = None,
        allow_all: bool = False,
        idle_cleanup_interval: int = 300,
    ) -> None:
        self._agent_manager = agent_manager
        self._allowed_users = allowed_users or {}
        self._allow_all = allow_all
        self._idle_cleanup_interval = idle_cleanup_interval
        self._channels: dict[str, BaseChannel] = {}
        self._cleanup_task: asyncio.Task[None] | None = None
        self._active_chat_tasks: dict[tuple[str, str], asyncio.Task[str]] = {}
        self._commands: dict[str, CommandHandler] = {
            "/help": self._cmd_help,
            "/start": self._cmd_help,
            "/new": self._cmd_new,
            "/reset": self._cmd_new,
            "/stop": self._cmd_stop,
            "/cancel": self._cmd_stop,
            "/model": self._cmd_model,
            "/mode": self._cmd_mode,
            "/ws": self._cmd_workspace,
            "/soul": self._cmd_soul,
            "/status": self._cmd_status,
            "/id": self._cmd_id,
        }

    def register_channel(self, channel: BaseChannel) -> None:
        if channel.name in self._channels:
            raise ValueError(f"Channel '{channel.name}' is already registered.")
        self._channels[channel.name] = channel
        logger.info("Registered channel: %s", channel.name)

    def _is_authorized(self, platform: str, user_id: str) -> bool:
        if self._allow_all:
            return True
        platform_allowlist = self._allowed_users.get(platform, set())
        if "*" in platform_allowlist:
            return True
        return user_id in platform_allowlist

    async def handle_incoming(self, msg: IncomingMessage) -> None:
        """Validate, route, and reply to an incoming message from any channel."""
        text = msg.text.strip()
        if not text and not msg.attachments:
            return

        channel = self._channels.get(msg.platform)
        if channel is None:
            logger.warning("Received message from unregistered channel: %s", msg.platform)
            return

        if not self._is_authorized(msg.platform, msg.user_id):
            logger.warning(
                "Unauthorized access blocked: platform=%s user_id=%s",
                msg.platform,
                msg.user_id,
            )
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                f"未授权访问。如需使用，请将你的 user_id (`{msg.user_id}`) 加入白名单。",
            )
            return

        if text.startswith("/"):
            handled = await self._handle_command(channel, msg, text)
            if handled:
                return

        if self._agent_manager.is_busy(msg.platform, msg.chat_id):
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                "上一条请求仍在处理中，你的消息已加入排队（可发送 /stop 中断当前任务）。",
            )

        session_key = (msg.platform, msg.chat_id)
        typing_task = asyncio.create_task(self._typing_loop(channel, msg.chat_id))
        stream_msg_id: str | None = None
        if channel.supports_streaming_edit:
            with contextlib.suppress(Exception):
                stream_msg_id = await channel.send_placeholder(msg.chat_id, "⏳ 思考中...")

        started_at = time.monotonic()
        last_stream_edit = 0.0
        last_wx_progress = started_at
        last_status_note = ""

        async def _on_progress(accumulated_text: str, status_note: str) -> None:
            nonlocal last_stream_edit, last_wx_progress, last_status_note
            now = time.monotonic()

            if status_note:
                last_status_note = status_note

            if channel.supports_streaming_edit and stream_msg_id is not None:
                if now - last_stream_edit < 1.2:
                    return
                preview = accumulated_text.strip()
                if not preview and last_status_note:
                    display = f"{last_status_note}..."
                elif preview:
                    max_preview = max(200, channel.max_message_length - 64)
                    if len(preview) > max_preview:
                        preview = preview[:max_preview] + "\n..."
                    header = f"{last_status_note}\n\n" if last_status_note and not accumulated_text else ""
                    display = f"{header}{preview} ▌"
                else:
                    return
                last_stream_edit = now
                with contextlib.suppress(Exception):
                    await channel.edit_rich_text(msg.chat_id, stream_msg_id, display)
                return

            # Non-editable channels (e.g. Weixin): send throttled tool-progress notices
            if (
                status_note
                and (now - started_at) >= 5.0
                and (now - last_wx_progress) >= 10.0
            ):
                last_wx_progress = now
                with contextlib.suppress(Exception):
                    await channel.send_text(msg.chat_id, status_note)

        chat_task = asyncio.create_task(
            self._agent_manager.chat(
                msg.platform,
                msg.chat_id,
                text,
                attachments=msg.attachments,
                on_progress=_on_progress,
            )
        )
        self._active_chat_tasks[session_key] = chat_task
        try:
            reply = await chat_task
        except asyncio.CancelledError:
            reply = "当前任务已中断。"
        except asyncio.TimeoutError:
            reply = "请求处理超时，已自动重置当前会话连接，请重试或简化任务。"
        except Exception as exc:
            logger.exception("Agent failed for %s/%s", msg.platform, msg.chat_id)
            reply = f"处理请求时出错：{exc}"
        finally:
            if self._active_chat_tasks.get(session_key) is chat_task:
                self._active_chat_tasks.pop(session_key, None)
            typing_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await typing_task

        if not reply:
            reply = "（无文本输出）"

        session_info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        search_dirs = session_info.get("workspaces") or []
        outbound_atts = extract_local_attachments(reply, search_dirs=search_dirs)
        if outbound_atts:
            reply = strip_delivered_media_links(
                reply, {att.path for att, _ in outbound_atts}, search_dirs=search_dirs
            )
            if not reply.strip():
                reply = "（附件已发送）"

        chunks = split_text(reply, channel.max_message_length)
        if stream_msg_id is not None and chunks:
            try:
                await channel.edit_rich_text(msg.chat_id, stream_msg_id, chunks[0])
                chunks = chunks[1:]
            except Exception:
                logger.debug("Final edit_rich_text failed; sending normally.")

        for chunk in chunks:
            await self._retry_send(channel, channel.send_rich_text, msg.chat_id, chunk)

        for attachment, caption in outbound_atts:
            logger.info(
                "Sending outbound attachment %s (%s) via %s",
                attachment.filename,
                attachment.path,
                channel.name,
            )
            await self._retry_send(
                channel,
                channel.send_attachment,
                msg.chat_id,
                attachment,
                caption,
                retries=2,
                raise_on_failure=False,
            )

    async def _handle_command(
        self, channel: BaseChannel, msg: IncomingMessage, text: str
    ) -> bool:
        parts = text.split(maxsplit=1)
        cmd = parts[0].lower().split("@", maxsplit=1)[0]
        arg = parts[1].strip() if len(parts) > 1 else ""

        handler = self._commands.get(cmd)
        if handler is None:
            return False

        await handler(channel, msg, arg)
        return True

    async def _cmd_help(
        self, channel: BaseChannel, msg: IncomingMessage, _arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        mode = self._format_mode_label(info.get("permission_mode", "ro"))
        help_text = (
            "Antigravity Bot 可用命令：\n"
            "/new (或 /reset) - 新建对话，清空当前上下文\n"
            "/stop (或 /cancel) - 中断当前正在执行的任务\n"
            "/model [模型名] - 查看或切换模型（如 /model gemini-4-hydrogen）\n"
            "/mode [ro|rw|turbo] - 查看或切换权限模式（只读 / 读写 / 全自动）\n"
            "/ws [路径] - 查看或切换工作区目录\n"
            "/soul [人设] - 查看或切换机器人人设（/soul default 恢复默认）\n"
            "/status - 查看当前会话状态\n"
            "/id - 查看你的 user_id 和 chat_id\n"
            "/help - 显示本帮助\n\n"
            f"当前模型：{info['model']}\n"
            f"当前权限：{mode}"
        )
        await self._retry_send(channel, channel.send_text, msg.chat_id, help_text)

    async def _cmd_new(
        self, channel: BaseChannel, msg: IncomingMessage, _arg: str
    ) -> None:
        existed = await self._agent_manager.reset_session(msg.platform, msg.chat_id)
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        prefix = "已开启新会话（旧上下文已清空）。" if existed else "已准备好新会话。"
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"{prefix}\n当前模型：{info['model']}",
        )

    async def _cmd_stop(
        self, channel: BaseChannel, msg: IncomingMessage, _arg: str
    ) -> None:
        task = self._active_chat_tasks.get((msg.platform, msg.chat_id))
        if task is not None and not task.done():
            task.cancel()
            await self._retry_send(channel, channel.send_text, msg.chat_id, "正在中断当前任务...")
            return
        await self._retry_send(channel, channel.send_text, msg.chat_id, "当前没有正在执行的任务。")

    async def _retry_send(
        self,
        channel: BaseChannel,
        sender: Callable[..., Awaitable[None]],
        *args: object,
        retries: int = 3,
        raise_on_failure: bool = True,
    ) -> None:
        for attempt in range(1, retries + 1):
            try:
                await sender(*args)
                return
            except Exception:
                if attempt >= retries:
                    logger.exception(
                        "Failed to deliver payload via %s after %d attempts",
                        channel.name,
                        retries,
                    )
                    if raise_on_failure:
                        raise
                    return
                await asyncio.sleep(attempt)

    async def _cmd_model(
        self, channel: BaseChannel, msg: IncomingMessage, arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        if not arg:
            models = (
                CLI_COMMON_MODELS
                if info.get("backend") == "cli"
                else SDK_COMMON_MODELS
            )
            options = [(m, f"/model {m}") for m in models]
            options.append(("恢复默认", "/model default"))
            await self._retry_send(
                channel,
                channel.send_options,
                msg.chat_id,
                f"当前模型：{info['model']}（后端：{info.get('backend', 'cli')}）\n请选择要切换的模型：",
                options,
            )
            return

        new_model = None if arg.lower() == "default" else arg
        await self._agent_manager.set_model(msg.platform, msg.chat_id, new_model)
        display_name = new_model or "SDK 默认"
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"已将当前会话模型切换为：{display_name}（已重置上下文，下一条消息生效）。",
        )

    @staticmethod
    def _format_mode_label(permission_mode: str) -> str:
        return {
            "ro": "只读安全 (ro)",
            "rw": "读写与命令执行 (rw)",
            "turbo": "Turbo 全自动免确认 (turbo)",
        }.get(permission_mode, "只读安全 (ro)")

    async def _cmd_mode(
        self, channel: BaseChannel, msg: IncomingMessage, arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        current_mode = self._format_mode_label(info.get("permission_mode", "ro"))

        if not arg:
            await self._retry_send(
                channel,
                channel.send_options,
                msg.chat_id,
                f"当前权限模式：{current_mode}\n请选择权限模式：",
                [
                    ("只读安全 (ro)", "/mode ro"),
                    ("读写与命令执行 (rw)", "/mode rw"),
                    ("Turbo 全自动 (turbo)", "/mode turbo"),
                ],
            )
            return

        target = arg.lower()
        if target not in {"ro", "rw", "turbo"}:
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                "无效参数，请使用 `/mode ro`、`/mode rw` 或 `/mode turbo`。",
            )
            return

        want_rw = target in {"rw", "turbo"}
        if want_rw and not info["capabilities"] and not self._agent_manager.allow_mode_switch:
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                "当前服务端禁止通过聊天提权到 rw/turbo 模式。\n"
                "如需开启，请在服务端 .env 中设置 AGENT_ALLOW_MODE_SWITCH=true。",
            )
            return

        await self._agent_manager.set_permission_mode(msg.platform, msg.chat_id, target)
        new_mode = self._format_mode_label(target)
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"已切换权限模式为：{new_mode}（已重置上下文，下一条消息生效）。",
        )

    async def _cmd_workspace(
        self, channel: BaseChannel, msg: IncomingMessage, arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        current_ws = ", ".join(info["workspaces"]) if info["workspaces"] else "未限制"
        if not arg:
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                f"当前工作区：{current_ws}\n"
                "切换示例：/ws ~/projects/my-app（多个路径用逗号分隔）",
            )
            return

        resolved: list[str] = []
        created: list[str] = []
        for raw_path in arg.split(","):
            raw_path = raw_path.strip()
            if not raw_path:
                continue
            p = Path(raw_path).expanduser().resolve()
            if p.exists() and not p.is_dir():
                await self._retry_send(
                    channel, channel.send_text, msg.chat_id, f"路径已存在且不是目录：{p}"
                )
                return
            if not p.exists():
                try:
                    p.mkdir(parents=True, exist_ok=True)
                    created.append(str(p))
                except OSError as exc:
                    await self._retry_send(
                        channel, channel.send_text, msg.chat_id, f"创建目录失败：{p}（{exc}）"
                    )
                    return
            resolved.append(str(p))

        if not resolved:
            await self._retry_send(
                channel, channel.send_text, msg.chat_id, "请提供有效的工作区目录路径。"
            )
            return

        await self._agent_manager.set_workspaces(msg.platform, msg.chat_id, resolved)
        extra = f"\n已自动创建目录：{', '.join(created)}" if created else ""
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"已切换工作区为：{', '.join(resolved)}（已重置上下文，下一条消息生效）。{extra}",
        )

    async def _cmd_soul(
        self, channel: BaseChannel, msg: IncomingMessage, arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        if not arg:
            await self._retry_send(
                channel,
                channel.send_text,
                msg.chat_id,
                f"当前 Soul 人设：\n{info.get('soul', '')}\n\n"
                "修改示例：/soul 你是一个严谨的高级架构师\n"
                "恢复默认：/soul default",
            )
            return

        new_soul = None if arg.lower() == "default" else arg
        await self._agent_manager.set_soul(msg.platform, msg.chat_id, new_soul)
        label = "已恢复默认 Soul 人设" if new_soul is None else f"已更新 Soul 人设为：{new_soul}"
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"{label}（已重置上下文，下一条消息生效）。",
        )

    async def _cmd_status(
        self, channel: BaseChannel, msg: IncomingMessage, _arg: str
    ) -> None:
        info = self._agent_manager.get_session_status(msg.platform, msg.chat_id)
        mode = self._format_mode_label(info.get("permission_mode", "ro"))
        active = "运行中" if info["active"] else "待唤醒（下一条消息启动）"
        ws_display = ", ".join(info["workspaces"]) if info["workspaces"] else "默认"
        conv_id = info.get("conversation_id")
        conv_display = conv_id[:8] + "..." if conv_id else "新会话"
        persist_display = "已开启" if info.get("persistence_enabled") else "未开启"
        await self._retry_send(
            channel,
            channel.send_options,
            msg.chat_id,
            f"平台：{msg.platform}（后端：{info.get('backend', 'cli')}）\n"
            f"会话状态：{active}（持久化：{persist_display}，ID：{conv_display}）\n"
            f"当前模型：{info['model']}\n"
            f"工作区：{ws_display}\n"
            f"权限模式：{mode}\n"
            f"空闲回收：{info['ttl_seconds']} 秒\n"
            f"全局活跃会话数：{info['total_active_sessions']}",
            [
                ("新建对话", "/new"),
                ("切换模型", "/model"),
                ("切换权限", "/mode"),
            ],
        )

    async def _cmd_id(
        self, channel: BaseChannel, msg: IncomingMessage, _arg: str
    ) -> None:
        await self._retry_send(
            channel,
            channel.send_text,
            msg.chat_id,
            f"platform: {msg.platform}\nuser_id: {msg.user_id}\nchat_id: {msg.chat_id}",
        )

    @staticmethod
    async def _typing_loop(channel: BaseChannel, chat_id: str) -> None:
        while True:
            try:
                await channel.send_typing(chat_id)
            except Exception:
                logger.debug("Typing indicator failed for %s/%s", channel.name, chat_id)
            await asyncio.sleep(4)

    async def _idle_cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(self._idle_cleanup_interval)
            try:
                evicted = await self._agent_manager.evict_idle_sessions()
                if evicted:
                    logger.info("Evicted %d idle Agent session(s)", evicted)
            except Exception:
                logger.exception("Error during idle session cleanup")

    async def _run_channel_supervised(self, channel: BaseChannel) -> None:
        """Keep a channel running with exponential backoff on transient failures."""
        backoff = 3
        max_backoff = 60
        while True:
            started_at = time.monotonic()
            try:
                await channel.start(self.handle_incoming)
                # Clean exit (e.g. stop requested)
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                uptime = time.monotonic() - started_at
                if uptime > 60:
                    backoff = 3
                logger.exception(
                    "Channel '%s' crashed after %.1fs; reconnecting in %ds...",
                    channel.name,
                    uptime,
                    backoff,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, max_backoff)

    async def run(self) -> None:
        """Start all registered channels under supervision until stopped or cancelled."""
        if not self._channels:
            raise RuntimeError("No channels registered. Enable at least one channel.")

        self._cleanup_task = asyncio.create_task(self._idle_cleanup_loop())
        try:
            await asyncio.gather(
                *(
                    self._run_channel_supervised(ch)
                    for ch in self._channels.values()
                )
            )
        finally:
            await self.stop()

    async def stop(self) -> None:
        """Stop cleanup task, all channels, and all Agent sessions."""
        if self._cleanup_task is not None:
            self._cleanup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._cleanup_task
            self._cleanup_task = None

        for channel in self._channels.values():
            try:
                await channel.stop()
            except Exception:
                logger.exception("Failed to stop channel %s", channel.name)

        await self._agent_manager.close_all()
