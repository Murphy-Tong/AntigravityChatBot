import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from starlette.testclient import TestClient

from bot_gateway.config import GatewayConfig
from bot_gateway.core.agent_manager import AgentSessionManager
from bot_gateway.webui_server import create_webui_app


class TestWebUI(unittest.TestCase):
    def test_webui_api_endpoints_and_token_auth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                "AGENT_BACKEND=cli\n"
                "AGENT_PERMISSION_MODE=turbo\n"
                "WEBUI_TOKEN=secret123\n"
                f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )

            # Create a dummy dist dir with index.html
            dist_dir = tmp_path / "dist"
            dist_dir.mkdir()
            (dist_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")

            # Create a dummy log file
            (tmp_path / "gateway.log").write_text("line1\nline2\n", encoding="utf-8")

            app = create_webui_app(
                cfg=cfg,
                agent_manager=mgr,
                env_file=env_file,
                dist_dir=dist_dir,
                registered_channels=["weixin"],
            )
            client = TestClient(app)

            # Unauthorized without token
            r_unauth = client.get("/api/overview")
            self.assertEqual(r_unauth.status_code, 401)

            headers = {"Authorization": "Bearer secret123"}
            r_ok = client.get("/api/overview", headers=headers)
            self.assertEqual(r_ok.status_code, 200)
            self.assertEqual(r_ok.json()["permission_mode"], "turbo")
            self.assertEqual(r_ok.json()["channels"], ["weixin"])

            # Update session config
            r_sess = client.post(
                "/api/sessions/web/webui/config",
                headers=headers,
                json={"permission_mode": "rw", "soul": "test soul"},
            )
            self.assertEqual(r_sess.status_code, 200)
            self.assertEqual(r_sess.json()["status"]["permission_mode"], "rw")

            # List sessions
            r_list = client.get("/api/sessions", headers=headers)
            self.assertEqual(r_list.status_code, 200)
            self.assertEqual(len(r_list.json()["sessions"]), 1)

            # Update global config & verify .env updated
            r_cfg = client.post(
                "/api/config",
                headers=headers,
                json={"system_instructions": "new global soul", "permission_mode": "ro"},
            )
            self.assertEqual(r_cfg.status_code, 200)
            self.assertIn("AGENT_SYSTEM_INSTRUCTIONS=new global soul", env_file.read_text(encoding="utf-8"))

            # Logs endpoint
            r_logs = client.get("/api/logs?lines=10", headers=headers)
            self.assertEqual(r_logs.status_code, 200)
            self.assertEqual(r_logs.json()["lines"], ["line1", "line2"])

            # Upload image and verify inline file serving
            r_up = client.post(
                "/api/upload",
                headers=headers,
                files={"file": ("shot.png", b"\x89PNG\r\n\x1a\n", "image/png")},
                data={"chat_id": "webui"},
            )
            self.assertEqual(r_up.status_code, 200)
            up_data = r_up.json()
            self.assertEqual(up_data["kind"], "image")

            r_get = client.get(up_data["url"], headers=headers)
            self.assertEqual(r_get.status_code, 200)
            self.assertEqual(r_get.content, b"\x89PNG\r\n\x1a\n")

            # Static SPA served
            r_spa = client.get("/")
            self.assertEqual(r_spa.status_code, 200)
            self.assertIn("OK", r_spa.text)

    def test_chat_history_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                "AGENT_BACKEND=cli\n"
                f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )

            async def fake_chat(
                platform: str,
                chat_id: str,
                prompt: str,
                attachments: tuple = (),
                on_progress=None,
            ) -> str:
                if on_progress is not None:
                    await on_progress("思考中", "正在调用工具")
                return f"回复:{prompt}"

            mgr.chat = fake_chat  # type: ignore[method-assign]

            dist_dir = tmp_path / "dist"
            dist_dir.mkdir()
            (dist_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")

            app = create_webui_app(
                cfg=cfg, agent_manager=mgr, env_file=env_file, dist_dir=dist_dir
            )
            client = TestClient(app)

            self.assertEqual(client.get("/api/chats").json()["chats"], [])

            # 会话创建
            r_create = client.post("/api/chats", json={"title": "首个会话"})
            self.assertEqual(r_create.status_code, 201)
            created = r_create.json()["chat"]
            chat_id = created["chat_id"]
            self.assertTrue(chat_id.startswith("web-"))
            self.assertEqual(created["title"], "首个会话")
            self.assertEqual(created["messages"], [])

            # 流式对话将两边消息写入历史，并推送 chunk/done 事件
            r_stream = client.post(
                "/api/chat/stream",
                json={"chat_id": chat_id, "prompt": "帮我看看项目结构"},
            )
            self.assertEqual(r_stream.status_code, 200)
            self.assertIn("event: chunk", r_stream.text)
            self.assertIn("event: done", r_stream.text)
            self.assertIn("回复:帮我看看项目结构", r_stream.text)

            r_chat = client.get(f"/api/chats/{chat_id}")
            self.assertEqual(r_chat.status_code, 200)
            body = r_chat.json()
            self.assertEqual(len(body["messages"]), 2)
            self.assertEqual(body["messages"][0]["role"], "user")
            self.assertEqual(body["messages"][1]["role"], "assistant")
            self.assertIn("回复:", body["messages"][1]["content"])

            # 未知 chat_id 自动建会话并生成标题
            r_auto = client.post(
                "/api/chat/stream",
                json={"chat_id": "web-auto", "prompt": "第二条会话的第一句话"},
            )
            self.assertEqual(r_auto.status_code, 200)
            r_auto_chat = client.get("/api/chats/web-auto")
            self.assertEqual(r_auto_chat.status_code, 200)
            self.assertEqual(r_auto_chat.json()["title"], "第二条会话的第一句话")

            # 先创建后发言：标题仍由首条用户消息自动生成
            r_blank = client.post("/api/chats", json={})
            self.assertEqual(r_blank.status_code, 201)
            blank_id = r_blank.json()["chat"]["chat_id"]
            self.assertEqual(r_blank.json()["chat"]["title"], "")
            client.post(
                "/api/chat/stream",
                json={"chat_id": blank_id, "prompt": "先建会话后提问"},
            )
            self.assertEqual(
                client.get(f"/api/chats/{blank_id}").json()["title"], "先建会话后提问"
            )

            # 列表按更新时间倒序，并带有 message_count
            r_list = client.get("/api/chats")
            chats = r_list.json()["chats"]
            self.assertEqual(
                [c["chat_id"] for c in chats], [blank_id, "web-auto", chat_id]
            )
            self.assertEqual(chats[0]["message_count"], 2)

            # 重命名
            r_rename = client.post(f"/api/chats/{chat_id}/rename", json={"title": "改名了"})
            self.assertEqual(r_rename.status_code, 200)
            self.assertEqual(client.get(f"/api/chats/{chat_id}").json()["title"], "改名了")
            r_bad_rename = client.post(f"/api/chats/{chat_id}/rename", json={"title": "  "})
            self.assertEqual(r_bad_rename.status_code, 400)
            r_missing_rename = client.post("/api/chats/nope/rename", json={"title": "x"})
            self.assertEqual(r_missing_rename.status_code, 404)

            # 刷新后仍可读取（同进程重新加载 store）
            reloaded = create_webui_app(
                cfg=cfg, agent_manager=mgr, env_file=env_file, dist_dir=dist_dir
            )
            self.assertEqual(len(TestClient(reloaded).get("/api/chats").json()["chats"]), 3)

            # 删除
            r_delete = client.delete(f"/api/chats/{chat_id}")
            self.assertEqual(r_delete.status_code, 200)
            self.assertTrue(r_delete.json()["existed"])
            self.assertEqual(client.get(f"/api/chats/{chat_id}").status_code, 404)

    def test_profile_mode_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                f"AGENT_BACKEND=cli\nBOT_DATA_DIR={tmp_path}\n", encoding="utf-8"
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )
            dist_dir = tmp_path / "dist"
            dist_dir.mkdir()
            (dist_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")

            app = create_webui_app(
                cfg=cfg, agent_manager=mgr, env_file=env_file, dist_dir=dist_dir
            )
            client = TestClient(app)

            self.assertEqual(client.get("/api/profile").json()["mode"], "system")
            client.post("/api/profile", json={"mode": "neon"})
            self.assertEqual(client.get("/api/profile").json()["mode"], "system")
            client.post("/api/profile", json={"mode": "dark"})
            self.assertEqual(client.get("/api/profile").json()["mode"], "dark")

    def test_spa_served_after_late_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                "AGENT_BACKEND=cli\n"
                f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )

            # dist 尚不存在：后台构建期间的占位页
            dist_dir = tmp_path / "webui" / "dist"
            build_log = dist_dir.parent / "build.log"
            build_log.parent.mkdir(parents=True)
            build_log.write_text("vite v6.1.0 building for production...\n", encoding="utf-8")

            app = create_webui_app(
                cfg=cfg,
                agent_manager=mgr,
                env_file=env_file,
                dist_dir=dist_dir,
            )
            client = TestClient(app)

            r_pending = client.get("/")
            self.assertEqual(r_pending.status_code, 503)
            self.assertIn("正在后台构建", r_pending.text)
            self.assertIn("vite v6.1.0", r_pending.text)

            # 后台构建完成后无需重启即可服务
            dist_dir.mkdir(parents=True)
            (dist_dir / "index.html").write_text("<html><body>LATE</body></html>", encoding="utf-8")
            r_ready = client.get("/")
            self.assertEqual(r_ready.status_code, 200)
            self.assertIn("LATE", r_ready.text)

    def test_profile_defaults_from_env_and_shell_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                "AGENT_BACKEND=cli\n"
                "AGENT_NAME=小橘\n"
                f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            # 旧版本写下的历史默认名应被迁移到 AGENT_NAME
            (tmp_path / "webui_profile.json").write_text(
                json.dumps({"mode": "dark", "assistant_name": "Antigravity"}),
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            self.assertEqual(cfg.agent_name, "小橘")
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )
            dist_dir = tmp_path / "dist"
            dist_dir.mkdir()
            (dist_dir / "index.html").write_text(
                '<html lang="zh-CN" data-mode="light" data-pref-mode="system">'
                "<head><title>Antigravity</title></head><body>shell</body></html>",
                encoding="utf-8",
            )

            app = create_webui_app(
                cfg=cfg, agent_manager=mgr, env_file=env_file, dist_dir=dist_dir
            )
            client = TestClient(app)

            profile = client.get("/api/profile").json()
            self.assertEqual(profile["assistant_name"], "小橘")
            self.assertEqual(profile["mode"], "dark")

            shell = client.get("/").text
            self.assertIn('data-pref-mode="dark"', shell)
            self.assertIn("<title>小橘</title>", shell)
            self.assertNotIn("Antigravity</title>", shell)
            self.assertEqual(client.get("/").headers.get("cache-control"), "no-store")

            # 改模式后 shell 立刻跟着变，不能缓存住旧值
            client.post("/api/profile", json={"mode": "light"})
            self.assertIn('data-pref-mode="light"', client.get("/").text)

    def test_client_disconnect_keeps_agent_running(self) -> None:
        """手机会锁屏/切后台断开长连接，此时后台任务必须继续跑完并落库。"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_file = tmp_path / ".env"
            env_file.write_text(
                "AGENT_BACKEND=cli\n" f"BOT_DATA_DIR={tmp_path}\n",
                encoding="utf-8",
            )
            cfg = GatewayConfig.from_env(env_file, override=True)
            mgr = AgentSessionManager(
                backend=cfg.backend,
                permission_mode=cfg.permission_mode,
                state_file=cfg.session_state_file,
            )

            async def slow_chat(
                platform: str,
                chat_id: str,
                prompt: str,
                attachments: tuple = (),
                on_progress=None,
            ) -> str:
                # 比客户端断连更慢，确保断连发生在完成之前
                await asyncio.sleep(0.5)
                if on_progress is not None:
                    await on_progress("", "正在生成")
                await asyncio.sleep(0.2)
                return f"回复:{prompt}"

            mgr.chat = slow_chat  # type: ignore[method-assign]

            dist_dir = tmp_path / "dist"
            dist_dir.mkdir()
            (dist_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")

            app = create_webui_app(
                cfg=cfg, agent_manager=mgr, env_file=env_file, dist_dir=dist_dir
            )
            chat_id = TestClient(app).post("/api/chats", json={"title": "断连"}).json()["chat"][
                "chat_id"
            ]

            body = json.dumps({"chat_id": chat_id, "prompt": "还在吗"}).encode()
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": "/api/chat/stream",
                "raw_path": b"/api/chat/stream",
                "query_string": b"",
                "root_path": "",
                "headers": [(b"content-type", b"application/json")],
                "client": ("127.0.0.1", 54321),
                "server": ("127.0.0.1", 80),
            }

            async def scenario() -> None:
                delivered = False

                async def receive():
                    nonlocal delivered
                    if not delivered:
                        delivered = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    await asyncio.sleep(0.05)
                    return {"type": "http.disconnect"}

                async def send(message):
                    return None

                await app(scope, receive, send)
                # 客户端已断开，任务应在后台继续跑完
                await asyncio.sleep(1.2)

            asyncio.run(asyncio.wait_for(scenario(), timeout=10))

            stored = json.loads((tmp_path / "webui_chats.json").read_text(encoding="utf-8"))
            roles = [m["role"] for m in stored["chats"][chat_id]["messages"]]
            self.assertEqual(roles, ["user", "assistant"])
            self.assertEqual(
                stored["chats"][chat_id]["messages"][1]["content"], "回复:还在吗"
            )


if __name__ == "__main__":
    unittest.main()
