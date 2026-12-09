import asyncio
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from bot_gateway.core.agent_manager import AgentSessionManager
from bot_gateway.core.channel import BaseChannel
from bot_gateway.core.gateway import (
    BotGateway,
    extract_local_attachments,
    strip_delivered_media_links,
)
from bot_gateway.core.types import AttachmentKind, IncomingMessage


class DummyChannel(BaseChannel):
    name = "weixin"

    def __init__(self, *, streaming: bool = False) -> None:
        super().__init__()
        self.supports_streaming_edit = streaming
        self.sent_texts: list[str] = []
        self.sent_menus: list[tuple[str, list[tuple[str, str]]]] = []
        self.sent_attachments: list[tuple[str, str]] = []
        self.edits: list[tuple[str, str]] = []
        self.fail_send_count = 0

    async def start(self, on_message) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def send_text(self, chat_id: str, text: str) -> None:
        if self.fail_send_count > 0:
            self.fail_send_count -= 1
            raise RuntimeError("transient network error")
        self.sent_texts.append(text)

    async def send_options(self, chat_id: str, text: str, options: list[tuple[str, str]]) -> None:
        self.sent_menus.append((text, options))

    async def send_attachment(self, chat_id: str, attachment, caption: str = "") -> None:
        self.sent_attachments.append((attachment.filename, caption))

    async def send_placeholder(self, chat_id: str, text: str) -> str | None:
        self.edits.append(("placeholder", text))
        return "msg-1"

    async def edit_rich_text(self, chat_id: str, message_id: str, markdown_text: str) -> None:
        self.edits.append((message_id, markdown_text))


class TestGateway(unittest.IsolatedAsyncioTestCase):
    async def test_authorization_and_all_slash_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mgr = AgentSessionManager(allow_mode_switch=False)
            gw = BotGateway(mgr, allowed_users={"weixin": {"u1"}})
            ch = DummyChannel()
            gw.register_channel(ch)

            # Unauthorized user is blocked
            await gw.handle_incoming(IncomingMessage("weixin", "c1", "stranger", "hi"))
            self.assertIn("未授权访问", ch.sent_texts[-1])

            # All commands work without errors
            new_ws = tmp_path / "nested" / "ws"
            file_path = tmp_path / "not_a_dir.txt"
            file_path.write_text("x", encoding="utf-8")

            for cmd in [
                "/help",
                "/start",
                "/new",
                "/reset",
                "/model default",
                "/mode ro",
                "/mode rw",
                "/mode turbo",
                "/mode invalid",
                "/ws",
                f"/ws {new_ws}",
                f"/ws {file_path}",
                "/soul",
                "/soul 傲娇猫娘",
                "/soul default",
                "/id",
                "/stop",
            ]:
                await gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", cmd))

            self.assertTrue(new_ws.is_dir())
            self.assertTrue(any("已自动创建目录" in t for t in ch.sent_texts))
            self.assertTrue(any("不是目录" in t for t in ch.sent_texts))
            self.assertTrue(any("禁止通过聊天提权" in t for t in ch.sent_texts))
            self.assertTrue(any("user_id: u1" in t for t in ch.sent_texts))

            # Menu commands (/model, /mode, /status)
            for cmd in ["/model", "/mode", "/status"]:
                await gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", cmd))
            self.assertEqual(len(ch.sent_menus), 3)

    async def test_retry_streaming_and_outbound_attachment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_img = tmp_path / "chart.png"
            out_img.write_bytes(b"\x89PNG\r\n\x1a\n")

            fake_agy = tmp_path / "fake_agy"
            fake_agy.write_text(
                f"""#!{os.sys.executable}
import json, time
print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "view_file", "state": "ACTIVE"}}}}), flush=True)
time.sleep(0.05)
print(json.dumps({{"event": "result", "result": {{"conversation_id": "conv-1", "response": "结果如下：\\n![图表]({out_img})"}}}}), flush=True)
""",
                encoding="utf-8",
            )
            fake_agy.chmod(fake_agy.stat().st_mode | stat.S_IEXEC)

            gw = BotGateway(
                AgentSessionManager(backend="cli", agy_bin=str(fake_agy)),
                allowed_users={"weixin": {"u1"}},
            )
            ch = DummyChannel(streaming=True)
            gw.register_channel(ch)

            await gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", "画图"))
            self.assertEqual(ch.edits[0], ("placeholder", "⏳ 思考中..."))
            self.assertIn("结果如下", ch.edits[-1][1])
            self.assertNotIn("chart.png", ch.edits[-1][1])
            self.assertEqual(ch.sent_attachments, [("chart.png", "图表")])

            # Retry mechanism on send_text
            ch2 = DummyChannel(streaming=False)
            ch2.fail_send_count = 2
            gw2 = BotGateway(AgentSessionManager(), allowed_users={"weixin": {"u1"}})
            gw2.register_channel(ch2)

            orig_sleep = asyncio.sleep
            async def fast_sleep(_):
                await orig_sleep(0.005)
            asyncio.sleep = fast_sleep
            try:
                await gw2.handle_incoming(IncomingMessage("weixin", "c1", "u1", "/id"))
            finally:
                asyncio.sleep = orig_sleep
            self.assertEqual(len(ch2.sent_texts), 1)

    async def test_queue_notice_and_stop_cancellation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            slow_agy = tmp_path / "slow_agy"
            slow_agy.write_text(
                f"""#!{os.sys.executable}
import time
time.sleep(10)
""",
                encoding="utf-8",
            )
            slow_agy.chmod(slow_agy.stat().st_mode | stat.S_IEXEC)

            gw = BotGateway(
                AgentSessionManager(backend="cli", agy_bin=str(slow_agy)),
                allowed_users={"weixin": {"u1"}},
            )
            ch = DummyChannel()
            gw.register_channel(ch)

            t1 = asyncio.create_task(
                gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", "slow"))
            )
            await asyncio.sleep(0.05)
            t2 = asyncio.create_task(
                gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", "second"))
            )
            await asyncio.sleep(0.05)
            self.assertTrue(any("已加入排队" in msg for msg in ch.sent_texts))

            await gw.handle_incoming(IncomingMessage("weixin", "c1", "u1", "/stop"))
            await asyncio.gather(t1, t2)
            self.assertTrue(any("正在中断" in msg for msg in ch.sent_texts))
            self.assertTrue(any("已中断" in msg for msg in ch.sent_texts))

    async def test_channel_supervised_reconnect(self) -> None:
        class FlakyChannel(BaseChannel):
            name = "flaky"

            def __init__(self) -> None:
                super().__init__()
                self.attempts = 0

            async def start(self, on_message) -> None:
                self.attempts += 1
                if self.attempts == 1:
                    raise RuntimeError("transient disconnect")
                return None

            async def stop(self) -> None:
                return None

            async def send_text(self, chat_id: str, text: str) -> None:
                return None

        gw = BotGateway(AgentSessionManager())
        ch = FlakyChannel()
        gw.register_channel(ch)

        orig_sleep = asyncio.sleep
        async def fast_sleep(_):
            await orig_sleep(0.005)
        asyncio.sleep = fast_sleep
        try:
            await gw.run()
        finally:
            asyncio.sleep = orig_sleep
        self.assertEqual(ch.attempts, 2)

    def test_extract_local_attachments_filters_urls_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "doc.pdf"
            p.write_bytes(b"%PDF-1.4")
            md = (
                "![web](https://example.com/a.png)\n"
                "![missing](/no/such/file.png)\n"
                f"[报告](file://{p})"
            )
            atts = extract_local_attachments(md)
            self.assertEqual(len(atts), 1)
            self.assertEqual(atts[0][0].kind, AttachmentKind.FILE)
            self.assertEqual(atts[0][0].path, p.resolve())
            self.assertEqual(atts[0][1], "报告")

            # Relative path resolved against workspace search_dirs
            rel_atts = extract_local_attachments("![图](doc.pdf)", search_dirs=[tmp])
            self.assertEqual(len(rel_atts), 1)
            self.assertEqual(rel_atts[0][0].path, p.resolve())

            # file:/// URL form (leading slash before the drive letter on Windows)
            url_atts = extract_local_attachments(f"![图片](file:///{p.as_posix().lstrip('/')})")
            self.assertEqual(len(url_atts), 1)
            self.assertEqual(url_atts[0][0].path, p.resolve())

    def test_strip_delivered_media_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "chart.png"
            p.write_bytes(b"png")
            md = (
                "看图：\n"
                f"![图表](file:///{p.as_posix().lstrip('/')})\n"
                "\n"
                "![missing](/no/such/file.png)\n"
                "结束"
            )
            atts = extract_local_attachments(md)
            self.assertEqual(len(atts), 1)
            cleaned = strip_delivered_media_links(md, {a.path for a, _ in atts})
            self.assertNotIn("chart.png", cleaned)
            self.assertIn("missing", cleaned)
            self.assertIn("看图：", cleaned)
            self.assertIn("结束", cleaned)
            self.assertNotIn("\n\n\n", cleaned)


if __name__ == "__main__":
    unittest.main()
