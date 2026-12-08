import unittest

from bot_gateway.core.formatter import (
    markdown_to_plain_pretty,
    markdown_to_telegram_html,
)
from bot_gateway.core.gateway import split_text


class TestFormatter(unittest.TestCase):
    def test_telegram_html_escapes_and_formats(self) -> None:
        md = (
            "# Title\n"
            "**bold** *italic* ~~strike~~ `a < b & c`\n"
            "```python\nprint(\"<ok>\")\n```\n"
            "- [docs](https://example.com)"
        )
        out = markdown_to_telegram_html(md)
        self.assertIn("<b>Title</b>", out)
        self.assertIn("<b>bold</b>", out)
        self.assertIn("<i>italic</i>", out)
        self.assertIn("<s>strike</s>", out)
        self.assertIn("<code>a &lt; b &amp; c</code>", out)
        self.assertIn("&lt;ok&gt;", out)
        self.assertIn('<a href="https://example.com">docs</a>', out)
        self.assertIn("• ", out)

    def test_plain_pretty_cleans_markdown(self) -> None:
        md = "### 标题\n**加粗** - [链接](https://example.com)\n```\ncode\n```"
        out = markdown_to_plain_pretty(md)
        self.assertIn("【标题】", out)
        self.assertNotIn("**", out)
        self.assertIn("链接 (https://example.com)", out)
        self.assertIn("code", out)

    def test_split_text_prefers_newlines(self) -> None:
        self.assertEqual(split_text("short", 10), ["short"])
        text = "line1\nline2\nline3"
        chunks = split_text(text, 12)
        self.assertEqual(chunks, ["line1\nline2", "line3"])

    def test_split_text_hard_wraps_long_line(self) -> None:
        chunks = split_text("abcdefghij", 4)
        self.assertEqual(chunks, ["abcd", "efgh", "ij"])


if __name__ == "__main__":
    unittest.main()
