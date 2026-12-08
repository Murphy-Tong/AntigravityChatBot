import asyncio
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bot_gateway.cli_tools import manage_sessions, run_channel_login, run_doctor, show_config
from bot_gateway.config import GatewayConfig


class TestCliTools(unittest.TestCase):
    def test_help_and_version_flags(self) -> None:
        help_res = subprocess.run(
            [sys.executable, "-m", "bot_gateway.main", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(help_res.returncode, 0)
        self.assertIn("doctor", help_res.stdout)
        self.assertIn("sessions", help_res.stdout)

        ver_res = subprocess.run(
            [sys.executable, "-m", "bot_gateway.main", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ver_res.returncode, 0)
        self.assertIn("0.1.0", ver_res.stdout)

    def test_show_config_masks_secrets_and_sessions_clear(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_path = tmp_path / ".env"
            env_path.write_text(
                "AGENT_BACKEND=cli\n"
                "ENABLE_WEIXIN=true\n"
                "ENABLE_TELEGRAM=true\n"
                "TELEGRAM_BOT_TOKEN=123456789:SecretTokenValueXYZ\n"
                f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_path, override=True)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                show_config(cfg, env_path)
            out = buf.getvalue()
            self.assertNotIn("SecretTokenValueXYZ", out)
            self.assertIn("1234...eXYZ", out)

            cfg.session_state_file.write_text(
                json.dumps({"weixin:u1": {"model": None, "conversation_id": "c1", "workspaces": []}}),
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                manage_sessions(cfg, clear=False)
            self.assertIn("weixin:u1", buf2.getvalue())

            manage_sessions(cfg, clear=True)
            self.assertFalse(cfg.session_state_file.exists())

    def test_doctor_runs_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            cfg = GatewayConfig.from_env(env_path, override=True)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = run_doctor(cfg, env_path)
            self.assertIn(code, (0, 1))
            self.assertIn("环境诊断", buf.getvalue())

    def test_login_rejects_unknown_platform(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            cfg = GatewayConfig.from_env(env_path, override=True)
            with self.assertRaises(ValueError):
                asyncio.run(run_channel_login(cfg, env_path, platform="unknown_im"))


if __name__ == "__main__":
    unittest.main()
