import asyncio
import json
import logging
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from ..core.channel import BaseChannel, MessageHandler
from ..core.types import Attachment, AttachmentKind, IncomingMessage

logger = logging.getLogger(__name__)

DEFAULT_ILINK_BASE_URL = "https://ilinkai.weixin.qq.com"


def load_weixin_credentials(cred_path: Path) -> dict[str, str]:
    """Load saved Weixin iLink credentials from a JSON file."""
    data = json.loads(cred_path.read_text(encoding="utf-8"))
    required = ("account_id", "bot_token", "user_id")
    missing = [k for k in required if not data.get(k)]
    if missing:
        raise ValueError(f"Credentials file {cred_path} is missing fields: {missing}")
    return {
        "account_id": str(data["account_id"]),
        "bot_token": str(data["bot_token"]),
        "user_id": str(data["user_id"]),
        "base_url": str(data.get("base_url") or DEFAULT_ILINK_BASE_URL),
    }


def _print_qr_in_terminal(url: str) -> None:
    """Print an ASCII QR code if the optional `qrcode` package is installed."""
    try:
        import qrcode  # type: ignore[import-untyped]

        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except ImportError:
        pass


async def interactive_weixin_login(
    cred_path: Path,
    base_url: str = DEFAULT_ILINK_BASE_URL,
    timeout_seconds: int = 180,
) -> dict[str, str]:
    """Run interactive QR code login against the Weixin iLink API and save credentials."""
    import httpx

    base = base_url.rstrip("/")
    async with httpx.AsyncClient(base_url=base, timeout=30.0) as http:
        resp = await http.get("/ilink/bot/get_bot_qrcode", params={"bot_type": 3})
        resp.raise_for_status()
        qr_data = resp.json()

        qrcode_token = qr_data.get("qrcode")
        qr_url = qr_data.get("qrcode_img_content")
        if not qrcode_token or not qr_url:
            raise RuntimeError(f"Unexpected QR response from iLink: {qr_data}")

        print("\n=== 请使用微信「扫一扫」扫描下方二维码确认绑定 ClawBot ===")
        _print_qr_in_terminal(qr_url)
        print(f"如果终端未显示图形二维码，请在浏览器打开链接扫码：\n{qr_url}\n")

        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_status = None
        while asyncio.get_running_loop().time() < deadline:
            status_resp = await http.get(
                "/ilink/bot/get_qrcode_status",
                params={"qrcode": qrcode_token},
            )
            status_resp.raise_for_status()
            payload = status_resp.json()
            status = payload.get("status")

            if status != last_status:
                if status == "wait":
                    print("等待手机微信扫码...")
                elif status == "scaned":
                    print("已扫码，请在手机微信上点击「确认登录」...")
                last_status = status

            if status == "confirmed":
                creds = {
                    "account_id": str(payload.get("ilink_bot_id", "")),
                    "bot_token": str(payload.get("bot_token", "")),
                    "user_id": str(payload.get("ilink_user_id", "")),
                    "base_url": str(payload.get("baseurl") or base),
                }
                if not creds["account_id"] or not creds["bot_token"]:
                    raise RuntimeError(f"Login confirmed but credentials missing: {payload}")

                cred_path.parent.mkdir(parents=True, exist_ok=True)
                cred_path.write_text(
                    json.dumps(creds, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                print(f"\n登录成功！凭据已保存至：{cred_path}")
                print(f"你的 user_id 为：{creds['user_id']}（可填入白名单 WEIXIN_ALLOWED_USERS）")
                return creds

            await asyncio.sleep(2)

    raise TimeoutError("微信扫码登录超时，请重新运行登录命令。")


class WeixinIlinkChannel(BaseChannel):
    """Weixin personal ClawBot adapter backed by weixin-ilink-client."""

    name = "weixin"
    max_message_length = 2000

    def __init__(
        self,
        account_id: str,
        bot_token: str,
        user_id: str,
        state_file: Path,
        base_url: str = DEFAULT_ILINK_BASE_URL,
        attachments_dir: Path = Path("bot_gateway/data/attachments/weixin"),
    ) -> None:
        super().__init__()
        self._account_id = account_id
        self._bot_token = bot_token
        self._user_id = user_id
        self._state_file = state_file
        self._base_url = base_url
        self._attachments_dir = attachments_dir
        self._client: Any = None
        self._runner_task: asyncio.Task[Any] | None = None
        self._stopping = False

    async def _extract_inbound_attachments(
        self, message: Any, chat_id: str
    ) -> tuple[Attachment, ...]:
        """Extract and download inbound media items when supported by weixin-ilink-client."""
        download_fn = getattr(self._client, "download_media", None) or getattr(
            self._client, "download_item", None
        )
        media_items = (
            getattr(message, "media_items", None)
            or getattr(message, "attachments", None)
            or getattr(message, "items", None)
            or ()
        )
        single_media = getattr(message, "media", None)
        if single_media is not None and not media_items:
            media_items = (single_media,)

        if not media_items:
            return ()

        target_dir = self._attachments_dir / chat_id
        target_dir.mkdir(parents=True, exist_ok=True)
        results: list[Attachment] = []

        for item in media_items:
            data = getattr(item, "data", None)
            if data is None and callable(download_fn):
                try:
                    data = await download_fn(item)
                except Exception:
                    logger.warning("Failed to download Weixin media item", exc_info=True)
                    continue
            if not isinstance(data, (bytes, bytearray)):
                continue

            filename = getattr(item, "filename", None) or "attachment.bin"
            raw_kind = str(getattr(item, "kind", "")).lower()
            if "image" in raw_kind:
                kind = AttachmentKind.IMAGE
            elif "video" in raw_kind:
                kind = AttachmentKind.VIDEO
            elif "voice" in raw_kind or "audio" in raw_kind:
                kind = AttachmentKind.AUDIO
            else:
                kind = AttachmentKind.FILE

            local_path = target_dir / f"{uuid.uuid4().hex[:8]}_{Path(filename).name}"
            local_path.write_bytes(bytes(data))
            mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            results.append(
                Attachment(
                    kind=kind,
                    path=local_path.resolve(),
                    filename=filename,
                    mime_type=mime,
                )
            )
        return tuple(results)

    async def start(self, on_message: MessageHandler) -> None:
        from weixin_ilink_client import (  # type: ignore[import-not-found]
            AsyncWeixinIlinkClient,
            InboundMessage,
            JsonStateStore,
            WeixinCredentials,
        )

        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        credentials = WeixinCredentials(
            account_id=self._account_id,
            bot_token=self._bot_token,
            base_url=self._base_url,
            user_id=self._user_id,
        )
        state_store = JsonStateStore(self._state_file)

        async def _handle(message: InboundMessage) -> None:
            text = (getattr(message, "text", None) or "").strip()
            chat_id = str(message.from_user_id)
            attachments = await self._extract_inbound_attachments(message, chat_id)
            if not text and not attachments:
                return
            incoming = IncomingMessage(
                platform=self.name,
                chat_id=chat_id,
                user_id=chat_id,
                text=text,
                attachments=attachments,
                raw=message,
            )
            self._spawn_dispatch(on_message, incoming)

        self._stopping = False
        self._runner_task = asyncio.current_task()
        logger.info("Starting Weixin iLink channel (account_id=%s)...", self._account_id)
        async with AsyncWeixinIlinkClient(credentials, state_store=state_store) as client:
            self._client = client
            try:
                await client.run(_handle)
            except asyncio.CancelledError:
                logger.info("Weixin iLink channel stopped.")
                if not self._stopping:
                    raise
            finally:
                self._client = None
                self._runner_task = None

    async def stop(self) -> None:
        self._stopping = True
        if self._runner_task is not None and not self._runner_task.done():
            self._runner_task.cancel()
        await self._cancel_pending_tasks()

    async def send_text(self, chat_id: str, text: str) -> None:
        if self._client is None:
            raise RuntimeError("Weixin iLink client is not running.")
        await self._client.send_text(chat_id, text)

    async def send_attachment(
        self, chat_id: str, attachment: Attachment, caption: str = ""
    ) -> None:
        if self._client is None:
            raise RuntimeError("Weixin iLink client is not running.")
        from weixin_ilink_client import (  # type: ignore[import-not-found]
            MediaKind,
            OutboundMediaItem,
            OutboundTextItem,
        )

        kind_map = {
            AttachmentKind.IMAGE: MediaKind.IMAGE,
            AttachmentKind.FILE: MediaKind.FILE,
            AttachmentKind.VIDEO: getattr(MediaKind, "VIDEO", MediaKind.FILE),
            AttachmentKind.AUDIO: getattr(MediaKind, "VOICE", MediaKind.FILE),
        }
        media_kind = kind_map.get(attachment.kind, MediaKind.FILE)
        data = attachment.path.read_bytes()

        items: list[Any] = []
        if caption:
            items.append(OutboundTextItem(caption))
        items.append(OutboundMediaItem(media_kind, data, attachment.filename))
        await self._client.send_items(chat_id, tuple(items))

    async def send_typing(self, chat_id: str) -> None:
        if self._client is None:
            return
        send_typing_fn = getattr(self._client, "send_typing", None)
        if callable(send_typing_fn):
            await send_typing_fn(chat_id)
