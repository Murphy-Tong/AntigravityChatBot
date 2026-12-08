import contextlib
import io
import plistlib
import unittest
from pathlib import Path

from bot_gateway.autostart import (
    MAC_LABEL,
    autostart_status,
    render_launchd_plist,
    render_systemd_unit,
    render_windows_startup_vbs,
)


class TestAutostart(unittest.TestCase):
    def test_render_launchd_plist(self) -> None:
        raw = render_launchd_plist(
            Path("/tmp/venv/bin/python"),
            Path("/tmp/work"),
            Path("/tmp/work/bot_gateway/.env"),
            Path("/tmp/work/bot_gateway/data/gateway.log"),
        )
        data = plistlib.loads(raw)
        self.assertEqual(data["Label"], MAC_LABEL)
        self.assertTrue(data["RunAtLoad"])
        self.assertEqual(data["WorkingDirectory"], "/tmp/work")
        self.assertEqual(data["EnvironmentVariables"]["BOT_DAEMON_CHILD"], "1")
        self.assertIn("bot_gateway.main", data["ProgramArguments"])

    def test_render_systemd_unit(self) -> None:
        unit = render_systemd_unit(
            Path("/tmp/venv/bin/python"),
            Path("/tmp/work"),
            Path("/tmp/work/bot_gateway/.env"),
            Path("/tmp/work/bot_gateway/data/gateway.log"),
        )
        self.assertIn("ExecStart=/tmp/venv/bin/python -m bot_gateway.main --env /tmp/work/bot_gateway/.env", unit)
        self.assertIn("Restart=on-failure", unit)
        self.assertIn("WantedBy=default.target", unit)

    def test_render_windows_startup_vbs(self) -> None:
        vbs = render_windows_startup_vbs(
            Path(r"C:\ant"),
            Path(r"C:\ant\start_bot.bat"),
        )
        self.assertIn("WScript.Shell", vbs)
        self.assertIn("start_bot.bat", vbs)
        self.assertIn(", 0, False", vbs)

    def test_autostart_status_runs(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            autostart_status()
        self.assertIn("开机自启", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
