import asyncio
import json
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path

from bot_gateway.core.agent_manager import AgentSessionManager
from bot_gateway.core.types import Attachment, AttachmentKind


class TestAgentManagerCLI(unittest.IsolatedAsyncioTestCase):
    async def test_stream_json_parsing_nested_events(self) -> None:
        lines = [
            '{"event":"init","conversation_id":"conv-1111"}',
            '{"event":"step_update","step_update":{"conversation_id":"conv-1111","step_index":0,"state":"DONE","step_type":"user_input"}}',
            '{"event":"step_update","step_update":{"conversation_id":"conv-1111","step_index":1,"state":"ACTIVE","step_type":"run_command"}}',
            '{"event":"step_update","step_update":{"conversation_id":"conv-1111","step_index":2,"state":"ACTIVE","step_type":"agent_response","text_delta":"Hel"}}',
            '{"event":"result","result":{"conversation_id":"conv-1111","status":"SUCCESS","response":"Hello World\\n"}}',
        ]
        parsed = [AgentSessionManager._extract_stream_event(line) for line in lines]
        self.assertEqual(parsed[0][2], "conv-1111")
        self.assertEqual(parsed[2][1], "🔧 正在执行: run_command")
        self.assertEqual(parsed[3][0], "Hel")
        self.assertEqual(parsed[4][0], "Hello World\n")
        self.assertTrue(parsed[4][3])

    async def test_cli_persistence_alias_and_self_heal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_agy = tmp_path / "fake_agy"
            calls_log = tmp_path / "calls.jsonl"
            state_file = tmp_path / "sessions_state.json"
            missing_ws = tmp_path / "auto_created_ws"

            fake_agy.write_text(
                f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
with open({str(calls_log)!r}, "a") as f:
    f.write(json.dumps({{"args": args, "cwd": os.getcwd()}}) + "\\n")
if "-r" in args and "FAIL_RESUME" in args:
    sys.stderr.write("expired\\n")
    sys.exit(1)
prompt = args[-1]
conv_id = args[args.index("-r") + 1] if "-r" in args else "agy-conv-abc123"
print(json.dumps({{"event": "result", "result": {{"conversation_id": conv_id, "response": f"cli:{{prompt}}"}}}}))
""",
                encoding="utf-8",
            )
            fake_agy.chmod(fake_agy.stat().st_mode | stat.S_IEXEC)

            mgr = AgentSessionManager(
                system_instructions="你是一只傲娇猫娘",
                backend="cli",
                agy_bin=str(fake_agy),
                default_model="gemini-4-hydrogen",
                default_workspaces=[str(missing_ws)],
                permission_mode="turbo",
                state_file=state_file,
            )
            r1 = await mgr.chat("weixin", "u1", "hello")
            self.assertIn("你是一只傲娇猫娘", r1)
            self.assertIn("hello", r1)
            self.assertTrue(missing_ws.is_dir())

            # Restart manager and verify state resume + alias mapping
            mgr2 = AgentSessionManager(
                backend="cli",
                agy_bin=str(fake_agy),
                state_file=state_file,
            )
            r2 = await mgr2.chat("weixin", "u1", "next")
            self.assertEqual(r2, "cli:next")

            # Resume failure triggers self-heal retry without -r
            r3 = await mgr2.chat("weixin", "u1", "FAIL_RESUME")
            self.assertEqual(r3, "cli:FAIL_RESUME")

            records = [json.loads(line) for line in calls_log.read_text().splitlines()]
            self.assertIn("--dangerously-skip-permissions", records[0]["args"])
            self.assertIn("Gemini 4 Hydrogen (Medium)", records[0]["args"])
            self.assertIn("你是一只傲娇猫娘", records[0]["args"][-1])
            self.assertNotIn("你是一只傲娇猫娘", records[1]["args"][-1])
            self.assertEqual(Path(records[0]["cwd"]).resolve(), missing_ws.resolve())
            self.assertNotIn("-r", records[0]["args"])
            self.assertIn("-r", records[1]["args"])
            self.assertIn("-r", records[2]["args"])
            self.assertNotIn("-r", records[3]["args"])

    async def test_cli_timeout_kills_hung_process(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            slow_agy = tmp_path / "slow_agy"
            slow_agy.write_text(
                f"""#!{sys.executable}
import time
time.sleep(10)
""",
                encoding="utf-8",
            )
            slow_agy.chmod(slow_agy.stat().st_mode | stat.S_IEXEC)

            mgr = AgentSessionManager(
                backend="cli",
                agy_bin=str(slow_agy),
                chat_timeout_seconds=0.15,
            )
            with self.assertRaises(asyncio.TimeoutError):
                await mgr.chat("weixin", "u1", "hang")


class TestAgentManagerSDK(unittest.IsolatedAsyncioTestCase):
    async def test_sdk_multimodal_resume_and_corrupt_heal(self) -> None:
        orig_google = sys.modules.get("google")
        orig_ag = sys.modules.get("google.antigravity")

        mock_ag = types.ModuleType("google.antigravity")
        mock_types = types.ModuleType("google.antigravity.types")

        class SessionContinuationMode:
            CREATE_OR_RESUME = "CREATE_OR_RESUME"

        class FakeImage:
            def __init__(self, path: str) -> None:
                self.path = path

            @classmethod
            def from_file(cls, path: str) -> "FakeImage":
                return cls(path)

        mock_types.SessionContinuationMode = SessionContinuationMode
        mock_types.Image = FakeImage
        mock_ag.types = mock_types

        captured_configs: list[dict] = []
        captured_payloads: list[object] = []
        fail_resume = False

        class FakeResp:
            def __init__(self, text: str) -> None:
                self._text = text

            def __aiter__(self):
                async def gen():
                    yield self._text

                return gen()

        class FakeAgent:
            def __init__(self, cfg: dict) -> None:
                self.cfg = cfg
                captured_configs.append(cfg)
                self.conversation_id = cfg.get("conversation_id") or "sdk-conv-xyz"

            async def __aenter__(self) -> "FakeAgent":
                if fail_resume and self.cfg.get("conversation_id"):
                    raise RuntimeError("corrupt trajectory")
                return self

            async def __aexit__(self, *args) -> None:
                return None

            async def chat(self, payload: object) -> FakeResp:
                captured_payloads.append(payload)
                return FakeResp("sdk:ok")

        mock_ag.Agent = FakeAgent
        mock_ag.LocalAgentConfig = lambda **kw: kw
        mock_ag.CapabilitiesConfig = lambda: {"rw": True}
        sys.modules["google"] = types.ModuleType("google")
        sys.modules["google.antigravity"] = mock_ag

        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                img = tmp_path / "test.png"
                img.write_bytes(b"\x89PNG\r\n\x1a\n")
                save_dir = tmp_path / "sessions"
                app_dir = tmp_path / "app"
                state_file = tmp_path / "state.json"

                mgr1 = AgentSessionManager(
                    backend="sdk",
                    save_dir=save_dir,
                    app_data_dir=app_dir,
                    state_file=state_file,
                )
                res = await mgr1.chat(
                    "weixin",
                    "u1",
                    "",
                    attachments=(Attachment(AttachmentKind.IMAGE, img, "test.png", "image/png"),),
                )
                self.assertEqual(res, "sdk:ok")
                self.assertIsInstance(captured_payloads[0], list)
                self.assertIsInstance(captured_payloads[0][1], FakeImage)
                await mgr1.close_all()

                # Resume across restart
                mgr2 = AgentSessionManager(
                    backend="sdk",
                    save_dir=save_dir,
                    app_data_dir=app_dir,
                    state_file=state_file,
                )
                await mgr2.chat("weixin", "u1", "follow-up")
                self.assertEqual(captured_configs[-1]["conversation_id"], "sdk-conv-xyz")
                self.assertEqual(
                    captured_configs[-1]["session_continuation_mode"],
                    "CREATE_OR_RESUME",
                )
                await mgr2.close_all()

                # Corrupt trajectory falls back to fresh session
                fail_resume = True
                mgr3 = AgentSessionManager(
                    backend="sdk",
                    save_dir=save_dir,
                    app_data_dir=app_dir,
                    state_file=state_file,
                )
                fail_resume = False
                # Trigger failure on first resume attempt only
                class OnceFailAgent(FakeAgent):
                    attempts = 0

                    async def __aenter__(self) -> "OnceFailAgent":
                        OnceFailAgent.attempts += 1
                        if OnceFailAgent.attempts == 1:
                            raise RuntimeError("corrupt trajectory")
                        return self

                mock_ag.Agent = OnceFailAgent
                await mgr3.chat("weixin", "u1", "heal")
                self.assertIsNone(captured_configs[-1].get("conversation_id"))
                await mgr3.close_all()
        finally:
            if orig_google is not None:
                sys.modules["google"] = orig_google
            else:
                sys.modules.pop("google", None)
            if orig_ag is not None:
                sys.modules["google.antigravity"] = orig_ag
            else:
                sys.modules.pop("google.antigravity", None)


if __name__ == "__main__":
    unittest.main()
