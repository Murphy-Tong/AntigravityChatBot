import os
import tempfile
import unittest
from pathlib import Path

from bot_gateway.config import GatewayConfig
from bot_gateway.main import _single_instance_lock


class TestConfigAndLock(unittest.TestCase):
    def test_config_from_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "AGENT_BACKEND=cli\n"
                "ENABLE_WEIXIN=true\n"
                "ENABLE_TELEGRAM=true\n"
                "WEIXIN_ALLOWED_USERS=u1,u2\n"
                f"BOT_DATA_DIR={tmp}\n",
                encoding="utf-8",
            )
            saved = {k: os.environ.pop(k, None) for k in (
                "AGENT_BACKEND",
                "ENABLE_WEIXIN",
                "ENABLE_TELEGRAM",
                "WEIXIN_ALLOWED_USERS",
                "BOT_DATA_DIR",
            )}
            try:
                cfg = GatewayConfig.from_env(env_path, override=True)
                self.assertEqual(cfg.backend, "cli")
                self.assertTrue(cfg.enable_weixin)
                self.assertTrue(cfg.enable_telegram)
                self.assertEqual(cfg.allowed_users["weixin"], {"u1", "u2"})
                self.assertEqual(cfg.data_dir, Path(tmp).resolve())
            finally:
                for k, v in saved.items():
                    if v is not None:
                        os.environ[k] = v
                    else:
                        os.environ.pop(k, None)

    def test_single_instance_lock_blocks_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / "gateway.lock"
            with _single_instance_lock(lock_path):
                with self.assertRaises(RuntimeError) as ctx:
                    with _single_instance_lock(lock_path):
                        pass
                self.assertIn("已在运行中", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
