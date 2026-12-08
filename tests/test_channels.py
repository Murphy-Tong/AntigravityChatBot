import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from weixin_ilink_client import MediaKind
from weixin_ilink_client.media import DownloadedMedia

from bot_gateway.channels.telegram import (
    TelegramChannel,
    extract_group_prompt,
    format_tg_chat_id,
    parse_tg_chat_target,
)
from bot_gateway.channels.weixin_ilink import WeixinIlinkChannel
from bot_gateway.core.types import AttachmentKind


class TestWeixinChannel(unittest.IsolatedAsyncioTestCase):
    async def test_inbound_media_filtering_outbound_and_typing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ch = WeixinIlinkChannel(
                account_id="acc",
                bot_token="tok",
                user_id="u1",
                state_file=tmp_path / "state.json",
                attachments_dir=tmp_path / "att",
            )
            fake_client = MagicMock()
            fake_client.download_media = AsyncMock(
                return_value=DownloadedMedia(
                    kind=MediaKind.IMAGE,
                    content=b"\x89PNG\r\n\x1a\n",
                    content_type="image/png",
                    file_name="pic.png",
                )
            )
            fake_client.send_media = AsyncMock()
            fake_client.set_typing = AsyncMock()
            ch._client = fake_client

            # Text item must be skipped; only image item is downloaded
            text_item = MagicMock(media_kind=None, media=None)
            img_item = MagicMock(media_kind=MediaKind.IMAGE, media=MagicMock())
            msg = MagicMock(items=(text_item, img_item))

            atts = await ch._extract_inbound_attachments(msg, "peer1")
            self.assertEqual(len(atts), 1)
            self.assertEqual(atts[0].kind, AttachmentKind.IMAGE)
            self.assertTrue(atts[0].path.is_file())
            self.assertEqual(fake_client.download_media.await_count, 1)

            await ch.send_attachment("peer1", atts[0], caption="说明")
            fake_client.send_media.assert_awaited_once()
            args, kwargs = fake_client.send_media.call_args
            self.assertEqual(args[0], "peer1")
            self.assertEqual(kwargs["kind"], MediaKind.IMAGE)
            self.assertEqual(kwargs["file_name"], "pic.png")
            self.assertEqual(kwargs["caption"], "说明")

            await ch.send_typing("peer1")
            fake_client.set_typing.assert_awaited_once_with("peer1", True)


class TestTelegramChannelHelpers(unittest.TestCase):
    def test_chat_and_topic_ids(self) -> None:
        self.assertEqual(format_tg_chat_id(-100123, 42), "-100123:42")
        self.assertEqual(parse_tg_chat_target("-100123:42"), (-100123, 42))
        self.assertEqual(parse_tg_chat_target("987654"), (987654, None))

    def test_group_prompt_filtering(self) -> None:
        ok, _ = extract_group_prompt("闲聊", "supergroup", 100, "ant_bot", reply_from_user_id=200)
        self.assertFalse(ok)

        ok, txt = extract_group_prompt("@ant_bot 查一下日志", "supergroup", 100, "ant_bot")
        self.assertTrue(ok)
        self.assertEqual(txt, "查一下日志")

        ok, txt = extract_group_prompt("继续", "group", 100, "ant_bot", reply_from_user_id=100)
        self.assertTrue(ok)
        self.assertEqual(txt, "继续")

        ok, _ = extract_group_prompt("/status@ant_bot", "group", 100, "ant_bot")
        self.assertTrue(ok)

        ok, txt = extract_group_prompt("hello", "private", 100, "ant_bot")
        self.assertTrue(ok)
        self.assertEqual(txt, "hello")

    def test_callback_data_shortening_over_64_bytes(self) -> None:
        tg = TelegramChannel(bot_token="dummy")
        self.assertEqual(tg._encode_callback_data("/mode rw"), "/mode rw")
        long_payload = "/model " + "X" * 80
        encoded = tg._encode_callback_data(long_payload)
        self.assertLessEqual(len(encoded.encode("utf-8")), 64)
        self.assertEqual(tg._callback_cache[encoded], long_payload)


if __name__ == "__main__":
    unittest.main()
