import html
import re

_CODE_BLOCK_RE = re.compile(r"```(?:\w+)?\n([\s\S]*?)```", re.MULTILINE)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_STRIKE_RE = re.compile(r"~~(.+?)~~")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_LIST_RE = re.compile(r"^(\s*)[-*]\s+", re.MULTILINE)


def markdown_to_telegram_html(text: str) -> str:
    """Convert standard Markdown to Telegram-safe HTML while preserving code blocks."""
    if not text:
        return ""

    placeholders: list[str] = []

    def _stash(html_fragment: str) -> str:
        token = f"\x00PH{len(placeholders)}\x00"
        placeholders.append(html_fragment)
        return token

    def _stash_code_block(match: re.Match[str]) -> str:
        code = html.escape(match.group(1).rstrip("\n"))
        return _stash(f"<pre><code>{code}</code></pre>")

    def _stash_inline_code(match: re.Match[str]) -> str:
        code = html.escape(match.group(1))
        return _stash(f"<code>{code}</code>")

    def _stash_link(match: re.Match[str]) -> str:
        label = html.escape(match.group(1))
        url = html.escape(match.group(2), quote=True)
        return _stash(f'<a href="{url}">{label}</a>')

    working = _CODE_BLOCK_RE.sub(_stash_code_block, text)
    working = _INLINE_CODE_RE.sub(_stash_inline_code, working)
    working = _LINK_RE.sub(_stash_link, working)

    # Escape remaining text before injecting HTML tags
    working = html.escape(working)

    working = _HEADING_RE.sub(r"<b>\1</b>", working)
    working = _BOLD_RE.sub(lambda m: f"<b>{m.group(1) or m.group(2)}</b>", working)
    working = _STRIKE_RE.sub(r"<s>\1</s>", working)
    working = _ITALIC_RE.sub(r"<i>\1</i>", working)
    working = _LIST_RE.sub(r"\1• ", working)

    for idx, fragment in enumerate(placeholders):
        working = working.replace(f"\x00PH{idx}\x00", fragment)

    return working


def markdown_to_plain_pretty(text: str) -> str:
    """Convert Markdown into clean, readable plain text for platforms without HTML/MD rendering."""
    if not text:
        return ""

    code_blocks: list[str] = []

    def _stash_block(match: re.Match[str]) -> str:
        token = f"\x00CB{len(code_blocks)}\x00"
        code_blocks.append(f"```\n{match.group(1).rstrip()}\n```")
        return token

    working = _CODE_BLOCK_RE.sub(_stash_block, text)
    working = _HEADING_RE.sub(r"【\1】", working)
    working = _BOLD_RE.sub(lambda m: m.group(1) or m.group(2), working)
    working = _STRIKE_RE.sub(r"\1", working)
    working = _LINK_RE.sub(r"\1 (\2)", working)
    working = _LIST_RE.sub(r"\1• ", working)

    for idx, block in enumerate(code_blocks):
        working = working.replace(f"\x00CB{idx}\x00", block)

    return working
