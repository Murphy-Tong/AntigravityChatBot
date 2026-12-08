import contextlib
import io
import unittest
from pathlib import Path

from bot_gateway.path_install import (
    RC_START_MARKER,
    add_path_to_rc_text,
    path_status,
    remove_path_from_rc_text,
    render_posix_wrapper,
    render_windows_wrapper,
)


class TestPathInstall(unittest.TestCase):
    def test_render_posix_wrapper_quotes_spaces(self) -> None:
        root = Path("/tmp/my ant project")
        script = render_posix_wrapper(root)
        expected = str((root / "start_bot.sh").resolve())
        self.assertIn("#!/usr/bin/env bash", script)
        self.assertIn(f"'{expected}'", script)
        self.assertIn('"$@"', script)

    def test_render_windows_wrapper(self) -> None:
        bat = render_windows_wrapper(Path(r"C:\ant"))
        self.assertIn("@echo off", bat)
        self.assertIn("start_bot.bat", bat)
        self.assertIn("%*", bat)

    def test_rc_add_and_remove_idempotent(self) -> None:
        original = "export FOO=bar\n"
        updated, added = add_path_to_rc_text(original, "$HOME/.local/bin")
        self.assertTrue(added)
        self.assertIn(RC_START_MARKER, updated)

        updated2, added2 = add_path_to_rc_text(updated, "$HOME/.local/bin")
        self.assertFalse(added2)
        self.assertEqual(updated2, updated)

        cleaned, removed = remove_path_from_rc_text(updated2)
        self.assertTrue(removed)
        self.assertEqual(cleaned.strip(), original.strip())

    def test_path_status_runs(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            path_status()
        self.assertIn("包装脚本", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
