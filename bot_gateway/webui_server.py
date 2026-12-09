import asyncio
import contextlib
import copy
import html as html_lib
import json
import logging
import mimetypes
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

from . import __version__
from .config import GatewayConfig
from .core.agent_manager import (
    CLI_COMMON_MODELS,
    SDK_COMMON_MODELS,
    AgentSessionManager,
)
from .core.gateway import extract_local_attachments, strip_delivered_media_links
from .core.types import Attachment, AttachmentKind

logger = logging.getLogger(__name__)

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}

_BUILDING_PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="3">
<title>WebUI 正在构建</title>
<style>
 body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
      background:#101014;color:#e5e5ea;
      font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
 .card{max-width:640px;padding:28px 32px;border:1px solid #2a2a33;border-radius:14px;background:#17171c}
 h1{margin:0 0 8px;font-size:16px;font-weight:600}
 pre{margin:16px 0 0;padding:12px;max-height:240px;overflow:auto;border-radius:8px;
     background:#0c0c10;color:#9aa0a6;font-size:12px;white-space:pre-wrap}
</style>
</head>
<body>
<div class="card">
<h1>WebUI 正在后台构建…</h1>
<div>前端产物 webui/dist 尚未生成，npm install &amp;&amp; npm run build 正在后台执行，完成后本页会自动刷新。</div>
<pre>__BUILD_LOG__</pre>
</div>
</body>
</html>
"""


class ChatStore:
    """Persisted web chat transcripts (title, timestamps, messages) in one JSON file."""

    MAX_MESSAGES = 500

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._chats: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.is_file():
            return
        with contextlib.suppress(Exception):
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            stored = raw.get("chats") if isinstance(raw, dict) else None
            if isinstance(stored, dict):
                self._chats = {
                    str(key): value
                    for key, value in stored.items()
                    if isinstance(value, dict)
                }

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_name(f"{self._path.name}.tmp")
        tmp_path.write_text(
            json.dumps({"chats": self._chats}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(self._path)

    @staticmethod
    def _summarize(text: str, limit: int = 28) -> str:
        flat = " ".join(str(text or "").split())
        if not flat:
            return ""
        return flat[:limit] + ("…" if len(flat) > limit else "")

    def _ensure(self, chat_id: str) -> dict[str, Any]:
        chat = self._chats.get(chat_id)
        if chat is None:
            now = time.time()
            chat = {"title": "", "created_at": now, "updated_at": now, "messages": []}
            self._chats[chat_id] = chat
        chat.setdefault("messages", [])
        return chat

    def list_chats(self) -> list[dict[str, Any]]:
        with self._lock:
            items: list[dict[str, Any]] = []
            for chat_id, chat in self._chats.items():
                messages = chat.get("messages") or []
                preview = ""
                for msg in reversed(messages):
                    if msg.get("role") == "assistant" and msg.get("content"):
                        preview = self._summarize(msg["content"], 60)
                        break
                items.append(
                    {
                        "chat_id": chat_id,
                        "title": chat.get("title") or "新对话",
                        "created_at": chat.get("created_at") or 0,
                        "updated_at": chat.get("updated_at") or 0,
                        "message_count": len(messages),
                        "preview": preview,
                    }
                )
            items.sort(key=lambda item: item["updated_at"], reverse=True)
            return items

    def get_chat(self, chat_id: str) -> dict[str, Any] | None:
        with self._lock:
            chat = self._chats.get(chat_id)
            return copy.deepcopy(chat) if chat is not None else None

    def create_chat(self, title: str = "") -> dict[str, Any]:
        with self._lock:
            chat_id = f"web-{uuid.uuid4().hex[:8]}"
            while chat_id in self._chats:
                chat_id = f"web-{uuid.uuid4().hex[:8]}"
            now = time.time()
            chat = {
                "title": title.strip(),
                "created_at": now,
                "updated_at": now,
                "messages": [],
            }
            self._chats[chat_id] = chat
            self._flush()
            return {"chat_id": chat_id, **copy.deepcopy(chat)}

    def rename_chat(self, chat_id: str, title: str) -> bool:
        with self._lock:
            chat = self._chats.get(chat_id)
            if chat is None:
                return False
            chat["title"] = title.strip()
            chat["updated_at"] = time.time()
            self._flush()
            return True

    def delete_chat(self, chat_id: str) -> bool:
        with self._lock:
            if self._chats.pop(chat_id, None) is None:
                return False
            self._flush()
            return True

    def append_message(
        self,
        chat_id: str,
        role: str,
        content: str,
        attachments: list[dict[str, Any]] | None = None,
        preview_text: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            chat = self._ensure(chat_id)
            now = time.time()
            message = {
                "id": f"m-{uuid.uuid4().hex[:12]}",
                "role": role,
                "content": content,
                "attachments": list(attachments or []),
                "created_at": now,
            }
            messages = chat["messages"]
            messages.append(message)
            if len(messages) > self.MAX_MESSAGES:
                del messages[: len(messages) - self.MAX_MESSAGES]
            if not chat.get("title") and role == "user":
                derived = self._summarize(preview_text or content)
                if derived:
                    chat["title"] = derived
            chat["updated_at"] = now
            self._flush()
            return copy.deepcopy(message)


class LazyStaticFiles:
    """Serve the SPA lazily so a background npm build can finish after startup."""

    def __init__(
        self,
        dist_dir: Path,
        build_log: Path,
        index_renderer: Any = None,
    ) -> None:
        self._dist_dir = dist_dir
        self._build_log = build_log
        self._index_renderer = index_renderer
        self._index_source: tuple[float, str] | None = None
        self._static: StaticFiles | None = None

    def _resolve(self) -> StaticFiles | None:
        if self._static is None and (self._dist_dir / "index.html").is_file():
            self._static = StaticFiles(directory=str(self._dist_dir), html=True)
        return self._static

    def _render_index(self) -> str | None:
        """Inject server-side profile state into the shell so first paint matches."""
        if self._index_renderer is None:
            return None
        index_path = self._dist_dir / "index.html"
        if not index_path.is_file():
            return None
        with contextlib.suppress(OSError):
            mtime = index_path.stat().st_mtime
            if self._index_source is None or self._index_source[0] != mtime:
                self._index_source = (mtime, index_path.read_text(encoding="utf-8"))
            # 每次按当前 profile 渲染，避免缓存住旧模式/旧名字
            return self._index_renderer(self._index_source[1])
        return None

    def _building_page(self) -> str:
        tail = ""
        if self._build_log.is_file():
            with contextlib.suppress(Exception):
                lines = self._build_log.read_text(
                    encoding="utf-8", errors="replace"
                ).splitlines()
                tail = "\n".join(lines[-12:])
        return _BUILDING_PAGE.replace(
            "__BUILD_LOG__", html_lib.escape(tail) or "等待 npm 输出…"
        )

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["method"] == "GET":
            if scope.get("path") in ("/", "/index.html"):
                rendered = self._render_index()
                if rendered is not None:
                    response = HTMLResponse(
                        rendered, headers={"Cache-Control": "no-store"}
                    )
                    await response(scope, receive, send)
                    return
        static = self._resolve()
        if static is not None:
            await static(scope, receive, send)
            return
        response = HTMLResponse(
            self._building_page(), status_code=503, headers={"Retry-After": "3"}
        )
        await response(scope, receive, send)


def _update_env_keys(env_path: Path, updates: dict[str, str]) -> None:
    """Update or append KEY=VALUE pairs in an .env file."""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", maxsplit=1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def create_webui_app(
    cfg: GatewayConfig,
    agent_manager: AgentSessionManager,
    env_file: Path,
    dist_dir: Path | None = None,
    registered_channels: list[str] | None = None,
) -> Starlette:
    """Create the Starlette ASGI app serving REST/SSE APIs and the Vue 3 SPA."""
    active_web_tasks: dict[str, asyncio.Task[str]] = {}
    served_files: dict[str, Attachment] = {}
    channels_list = list(registered_channels or [])
    chats = ChatStore(cfg.data_dir / "webui_chats.json")
    attachments_root = (cfg.data_dir / "attachments").resolve()

    def _attachment_url(local_path: Path) -> str:
        """Build a restart-safe URL for a file under the attachments directory."""
        with contextlib.suppress(ValueError):
            rel = local_path.resolve().relative_to(attachments_root)
            return "/api/attachments/" + "/".join(quote(part) for part in rel.parts)
        return ""

    def _register_served_file(att: Attachment) -> str:
        file_id = uuid.uuid4().hex
        served_files[file_id] = att
        if len(served_files) > 1000:
            oldest = next(iter(served_files))
            served_files.pop(oldest, None)
        return file_id

    def _is_authorized(request: Request) -> bool:
        if not cfg.webui_token:
            return True
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer ") and auth[7:].strip() == cfg.webui_token:
            return True
        if request.query_params.get("token", "").strip() == cfg.webui_token:
            return True
        return False

    def _unauthorized() -> JSONResponse:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    async def api_overview(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        models = CLI_COMMON_MODELS if cfg.backend == "cli" else SDK_COMMON_MODELS
        return JSONResponse(
            {
                "version": __version__,
                "backend": cfg.backend,
                "channels": channels_list,
                "common_models": list(models),
                "default_model": cfg.default_model or "",
                "default_workspaces": cfg.default_workspaces,
                "permission_mode": cfg.permission_mode,
                "system_instructions": agent_manager._system_instructions,
                "webui_url": f"http://{cfg.webui_host}:{cfg.webui_port}",
            }
        )

    async def api_sessions(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        items: list[dict[str, Any]] = []
        for (platform, chat_id), prefs in list(agent_manager._prefs.items()):
            items.append(
                {
                    "platform": platform,
                    "chat_id": chat_id,
                    "model": prefs.model or "",
                    "workspaces": prefs.workspaces,
                    "permission_mode": prefs.permission_mode,
                    "soul": prefs.soul or "",
                    "conversation_id": prefs.conversation_id or "",
                    "active": (platform, chat_id) in agent_manager._sessions
                    or bool(prefs.conversation_id),
                    "busy": agent_manager.is_busy(platform, chat_id),
                }
            )
        return JSONResponse({"sessions": items})

    async def api_update_session(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        platform = request.path_params["platform"]
        chat_id = request.path_params["chat_id"]
        body = await request.json()

        if body.get("reset"):
            await agent_manager.reset_session(platform, chat_id)
        if "model" in body:
            val = (body["model"] or "").strip() or None
            await agent_manager.set_model(platform, chat_id, val)
        if "permission_mode" in body and body["permission_mode"] in {"ro", "rw", "turbo"}:
            await agent_manager.set_permission_mode(
                platform, chat_id, body["permission_mode"]
            )
        if "workspaces" in body and isinstance(body["workspaces"], list):
            resolved = []
            for raw in body["workspaces"]:
                p = Path(str(raw)).expanduser().resolve()
                p.mkdir(parents=True, exist_ok=True)
                resolved.append(str(p))
            if resolved:
                await agent_manager.set_workspaces(platform, chat_id, resolved)
        if "soul" in body:
            soul_val = (body["soul"] or "").strip() or None
            await agent_manager.set_soul(platform, chat_id, soul_val)

        return JSONResponse(
            {"status": agent_manager.get_session_status(platform, chat_id)}
        )

    async def api_update_global_config(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body = await request.json()
        updates: dict[str, str] = {}

        if "system_instructions" in body:
            new_soul = str(body["system_instructions"]).strip()
            agent_manager._system_instructions = new_soul
            updates["AGENT_SYSTEM_INSTRUCTIONS"] = new_soul

        if "default_model" in body:
            new_model = str(body["default_model"]).strip()
            agent_manager._default_model = new_model or None
            updates["AGENT_MODEL"] = new_model

        if "permission_mode" in body and body["permission_mode"] in {"ro", "rw", "turbo"}:
            pm = body["permission_mode"]
            agent_manager._default_permission_mode = pm
            agent_manager._default_capabilities = pm in {"rw", "turbo"}
            updates["AGENT_PERMISSION_MODE"] = pm
            updates["AGENT_ENABLE_CAPABILITIES"] = str(pm in {"rw", "turbo"}).lower()

        if "default_workspaces" in body and isinstance(body["default_workspaces"], list):
            ws_list = []
            for raw in body["default_workspaces"]:
                p = Path(str(raw)).expanduser().resolve()
                p.mkdir(parents=True, exist_ok=True)
                ws_list.append(str(p))
            if ws_list:
                agent_manager._default_workspaces = ws_list
                updates["AGENT_WORKSPACES"] = ",".join(ws_list)

        if updates:
            _update_env_keys(env_file, updates)
            for k, v in updates.items():
                os.environ[k] = v

        return JSONResponse({"ok": True, "updated": list(updates.keys())})

    async def api_upload(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        form = await request.form()
        upload = form.get("file")
        chat_id = str(form.get("chat_id") or "webui").strip() or "webui"
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": "Missing file field"}, status_code=400)

        filename = Path(getattr(upload, "filename", None) or "upload.bin").name
        content = await upload.read()
        if not content:
            return JSONResponse({"error": "Empty file"}, status_code=400)

        target_dir = cfg.data_dir / "attachments" / "web" / chat_id
        target_dir.mkdir(parents=True, exist_ok=True)
        local_path = (target_dir / f"{uuid.uuid4().hex[:8]}_{filename}").resolve()
        local_path.write_bytes(content)

        mime = (
            getattr(upload, "content_type", None)
            or mimetypes.guess_type(filename)[0]
            or "application/octet-stream"
        )
        ext = local_path.suffix.lower()
        kind = (
            AttachmentKind.IMAGE
            if (mime.startswith("image/") or ext in _IMAGE_EXTS)
            else AttachmentKind.FILE
        )
        att = Attachment(kind=kind, path=local_path, filename=filename, mime_type=mime)
        file_id = _register_served_file(att)

        return JSONResponse(
            {
                "id": file_id,
                "kind": att.kind.value,
                "filename": att.filename,
                "mime_type": att.mime_type,
                "url": _attachment_url(local_path) or f"/api/files/{file_id}",
            }
        )

    async def api_get_file(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        file_id = request.path_params["file_id"]
        att = served_files.get(file_id)
        if att is None or not att.path.is_file():
            return JSONResponse({"error": "File not found"}, status_code=404)
        disposition = "inline" if att.kind == AttachmentKind.IMAGE else "attachment"
        return FileResponse(
            att.path,
            media_type=att.mime_type,
            filename=att.filename,
            content_disposition_type=disposition,
        )

    async def api_get_attachment(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        platform = Path(request.path_params["platform"]).name
        chat_id = Path(request.path_params["chat_id"]).name
        filename = Path(request.path_params["filename"]).name
        target = (attachments_root / platform / chat_id / filename).resolve()
        if not target.is_file() or target.parent != attachments_root / platform / chat_id:
            return JSONResponse({"error": "Attachment not found"}, status_code=404)
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        disposition = (
            "inline" if Path(filename).suffix.lower() in _IMAGE_EXTS else "attachment"
        )
        return FileResponse(
            target,
            media_type=mime,
            filename=filename,
            content_disposition_type=disposition,
        )

    async def api_chat_stream(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body = await request.json()
        prompt = str(body.get("prompt") or "").strip()
        chat_id = str(body.get("chat_id") or "webui").strip() or "webui"
        started_at = time.monotonic()
        client_host = request.client.host if request.client else "?"
        logger.info(
            "[stream] %s enter from=%s prompt=%r ua=%r",
            chat_id,
            client_host,
            prompt[:40],
            request.headers.get("user-agent", "")[:60],
        )
        attachment_ids = body.get("attachment_ids") or []
        attachments = tuple(
            served_files[fid]
            for fid in attachment_ids
            if isinstance(fid, str) and fid in served_files
        )
        if not prompt and not attachments:
            return JSONResponse({"error": "prompt or attachments required"}, status_code=400)

        in_meta: list[dict[str, Any]] = []
        for fid in attachment_ids:
            att = served_files.get(fid) if isinstance(fid, str) else None
            if att is None:
                continue
            in_meta.append(
                {
                    "id": fid,
                    "kind": att.kind.value,
                    "filename": att.filename,
                    "url": _attachment_url(att.path) or f"/api/files/{fid}",
                }
            )
        chats.append_message(
            chat_id,
            "user",
            prompt,
            attachments=in_meta,
            preview_text=prompt or (in_meta[0]["filename"] if in_meta else ""),
        )

        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        progress_count = 0

        async def _on_progress(accumulated: str, status_note: str) -> None:
            nonlocal progress_count
            progress_count += 1
            if progress_count == 1:
                logger.info(
                    "[stream] %s first chunk after %.1fs",
                    chat_id,
                    time.monotonic() - started_at,
                )
            await queue.put(
                {
                    "event": "chunk",
                    "data": json.dumps(
                        {"text": accumulated, "note": status_note},
                        ensure_ascii=False,
                    ),
                }
            )

        async def _run() -> str:
            try:
                reply = await agent_manager.chat(
                    "web",
                    chat_id,
                    prompt,
                    attachments=attachments,
                    on_progress=_on_progress,
                )
                status = agent_manager.get_session_status("web", chat_id)
                search_dirs = status.get("workspaces") or []
                outbound = extract_local_attachments(reply, search_dirs=search_dirs)
                if outbound:
                    reply = strip_delivered_media_links(
                        reply,
                        {att.path for att, _ in outbound},
                        search_dirs=search_dirs,
                    )
                    if not reply.strip():
                        reply = "（附件已发送）"
                out_meta = []
                for att, caption in outbound:
                    fid = _register_served_file(att)
                    out_meta.append(
                        {
                            "id": fid,
                            "kind": att.kind.value,
                            "filename": att.filename,
                            "caption": caption,
                            "url": f"/api/files/{fid}",
                        }
                    )
                chats.append_message(chat_id, "assistant", reply, attachments=out_meta)
                await queue.put(
                    {
                        "event": "done",
                        "data": json.dumps(
                            {
                                "reply": reply,
                                "text": reply,
                                "conversation_id": status.get("conversation_id") or "",
                                "attachments": out_meta,
                            },
                            ensure_ascii=False,
                        ),
                    }
                )
                return reply
            except asyncio.CancelledError:
                logger.warning(
                    "[stream] %s cancelled after %.1fs",
                    chat_id,
                    time.monotonic() - started_at,
                )
                await queue.put(
                    {
                        "event": "error",
                        "data": json.dumps({"message": "任务已中断"}, ensure_ascii=False),
                    }
                )
                raise
            except Exception as exc:
                logger.exception(
                    "[stream] %s agent failed after %.1fs",
                    chat_id,
                    time.monotonic() - started_at,
                )
                await queue.put(
                    {
                        "event": "error",
                        "data": json.dumps({"message": str(exc)}, ensure_ascii=False),
                    }
                )
                return ""
            finally:
                active_web_tasks.pop(chat_id, None)
                await queue.put(None)

        task = asyncio.create_task(_run())
        active_web_tasks[chat_id] = task

        # 立刻推一帧，别让 Safari 干等 10+ 秒首字节（手机网络容易判空闲）
        await queue.put(
            {
                "event": "chunk",
                "data": json.dumps(
                    {"text": "", "note": "正在思考…"}, ensure_ascii=False
                ),
            }
        )

        async def _event_gen():
            sent = 0
            try:
                while True:
                    item = await queue.get()
                    if item is None:
                        logger.info(
                            "[stream] %s finished events=%d elapsed=%.1fs",
                            chat_id,
                            sent,
                            time.monotonic() - started_at,
                        )
                        break
                    sent += 1
                    yield item
            finally:
                # 客户端断开（锁屏、切后台、Wi-Fi 抖动、Safari 长连接超时）时，
                # agent 任务继续跑完并落库，用户重新进入会话即可看到完整回复，
                # 而不是只剩一条孤立的用户消息。主动点“停止”才走 /api/chat/stop。
                if not task.done():
                    logger.warning(
                        "[stream] %s client closed after %.1fs events=%d (task keeps running)",
                        chat_id,
                        time.monotonic() - started_at,
                        sent,
                    )

        # ping=5：首字节可能晚到十几秒，缩短心跳让移动网络/代理不易误判断线
        return EventSourceResponse(_event_gen(), ping=5)

    async def api_chat_stop(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body = await request.json()
        chat_id = str(body.get("chat_id") or "webui").strip() or "webui"
        task = active_web_tasks.get(chat_id)
        if task is not None and not task.done():
            task.cancel()
            return JSONResponse({"stopped": True})
        return JSONResponse({"stopped": False})

    profile_file = cfg.data_dir / "webui_profile.json"
    avatar_dir = cfg.data_dir / "webui_avatars"
    default_profile = {
        "mode": "system",
        "assistant_name": cfg.agent_name,
        "assistant_avatar": "preset:cat-orange",
        "user_name": "Me",
        "user_avatar": "preset:user-minimal",
    }
    # 旧版本把人设名硬编码成产品名，读到该历史值就迁回 AGENT_NAME
    legacy_assistant_names = {"Antigravity"}

    def _read_profile() -> dict[str, str]:
        data = dict(default_profile)
        if profile_file.is_file():
            with contextlib.suppress(Exception):
                raw = json.loads(profile_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k in default_profile:
                        if isinstance(raw.get(k), str) and raw[k].strip():
                            data[k] = raw[k].strip()
        if (
            data["assistant_name"] in legacy_assistant_names
            and cfg.agent_name not in legacy_assistant_names
        ):
            data["assistant_name"] = cfg.agent_name
        return data

    def _render_index(shell: str) -> str:
        """Bake the single server-side profile into the SPA shell."""
        profile = _read_profile()
        mode = profile.get("mode", "system")
        if mode not in {"system", "light", "dark"}:
            mode = "system"
        name = html_lib.escape(profile.get("assistant_name") or cfg.agent_name)
        shell = shell.replace('data-pref-mode="system"', f'data-pref-mode="{mode}"', 1)
        return shell.replace("<title>Antigravity</title>", f"<title>{name}</title>", 1)

    async def api_get_profile(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        return JSONResponse(_read_profile())

    async def api_update_profile(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body = await request.json()
        profile = _read_profile()
        for k in default_profile:
            if k in body and isinstance(body[k], str):
                val = body[k].strip()
                if k == "mode" and val not in {"system", "light", "dark"}:
                    continue
                if val:
                    profile[k] = val
        profile_file.parent.mkdir(parents=True, exist_ok=True)
        profile_file.write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return JSONResponse({"ok": True, "profile": profile})

    async def api_upload_avatar(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": "Missing file field"}, status_code=400)
        raw_name = Path(getattr(upload, "filename", None) or "avatar.png").name
        ext = Path(raw_name).suffix.lower() or ".png"
        if ext not in _IMAGE_EXTS and ext != ".svg":
            return JSONResponse({"error": "Unsupported image format"}, status_code=400)
        content = await upload.read()
        if not content:
            return JSONResponse({"error": "Empty file"}, status_code=400)
        avatar_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"avatar_{uuid.uuid4().hex[:12]}{ext}"
        (avatar_dir / stored_name).write_bytes(content)
        return JSONResponse({"url": f"/api/avatars/{stored_name}"})

    async def api_get_avatar(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        filename = Path(request.path_params["filename"]).name
        target = (avatar_dir / filename).resolve()
        if not target.is_file() or target.parent != avatar_dir.resolve():
            return JSONResponse({"error": "Avatar not found"}, status_code=404)
        mime = mimetypes.guess_type(filename)[0] or "image/png"
        return FileResponse(target, media_type=mime, content_disposition_type="inline")

    async def api_logs(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        lines_count = min(500, max(10, int(request.query_params.get("lines", "120"))))
        log_file = cfg.data_dir / "gateway.log"
        if not log_file.is_file():
            return JSONResponse({"lines": []})
        raw_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        return JSONResponse({"lines": raw_lines[-lines_count:]})

    async def api_chats_list(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        return JSONResponse({"chats": chats.list_chats()})

    async def api_chats_create(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body: dict[str, Any] = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        title = str(body.get("title") or "").strip()[:64]
        return JSONResponse({"chat": chats.create_chat(title)}, status_code=201)

    async def api_chat_get(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        chat_id = request.path_params["chat_id"]
        chat = chats.get_chat(chat_id)
        if chat is None:
            return JSONResponse({"error": "Chat not found"}, status_code=404)
        return JSONResponse({"chat_id": chat_id, **chat})

    async def api_chat_rename(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        chat_id = request.path_params["chat_id"]
        body: dict[str, Any] = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        title = str(body.get("title") or "").strip()[:64]
        if not title:
            return JSONResponse({"error": "title required"}, status_code=400)
        if not chats.rename_chat(chat_id, title):
            return JSONResponse({"error": "Chat not found"}, status_code=404)
        return JSONResponse({"ok": True, "title": title})

    async def api_chat_delete(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        chat_id = request.path_params["chat_id"]
        existed = chats.delete_chat(chat_id)
        with contextlib.suppress(Exception):
            await agent_manager.reset_session("web", chat_id)
        return JSONResponse({"ok": True, "existed": existed})

    routes: list[Any] = [
        Route("/api/overview", api_overview, methods=["GET"]),
        Route("/api/profile", api_get_profile, methods=["GET"]),
        Route("/api/profile", api_update_profile, methods=["POST"]),
        Route("/api/avatar", api_upload_avatar, methods=["POST"]),
        Route("/api/avatars/{filename}", api_get_avatar, methods=["GET"]),
        Route("/api/sessions", api_sessions, methods=["GET"]),
        Route("/api/sessions/{platform}/{chat_id}/config", api_update_session, methods=["POST"]),
        Route("/api/chats", api_chats_list, methods=["GET"]),
        Route("/api/chats", api_chats_create, methods=["POST"]),
        Route("/api/chats/{chat_id}", api_chat_get, methods=["GET"]),
        Route("/api/chats/{chat_id}", api_chat_delete, methods=["DELETE"]),
        Route("/api/chats/{chat_id}/rename", api_chat_rename, methods=["POST"]),
        Route("/api/attachments/{platform}/{chat_id}/{filename}", api_get_attachment, methods=["GET"]),
        Route("/api/config", api_update_global_config, methods=["POST"]),
        Route("/api/upload", api_upload, methods=["POST"]),
        Route("/api/files/{file_id}", api_get_file, methods=["GET"]),
        Route("/api/chat/stream", api_chat_stream, methods=["POST"]),
        Route("/api/chat/stop", api_chat_stop, methods=["POST"]),
        Route("/api/logs", api_logs, methods=["GET"]),
    ]

    static_root = dist_dir or (Path(__file__).resolve().parent.parent / "webui" / "dist")
    build_log = static_root.parent / "build.log"
    routes.append(
        Mount(
            "/",
            app=LazyStaticFiles(static_root, build_log, index_renderer=_render_index),
            name="spa",
        )
    )

    app = Starlette(routes=routes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


def _is_private_lan_ip(ip: str) -> bool:
    """Return True if IPv4 address belongs to standard RFC1918 LAN ranges."""
    if ip.startswith("192.168.") or ip.startswith("10."):
        return True
    if ip.startswith("172."):
        parts = ip.split(".")
        if len(parts) == 4 and parts[1].isdigit() and 16 <= int(parts[1]) <= 31:
            return True
    return False


def _detect_lan_ip() -> str | None:
    """Best-effort detection of the primary LAN IPv4 address."""
    import socket
    import subprocess
    import sys

    if sys.platform == "darwin":
        for iface in ("en0", "en1"):
            with contextlib.suppress(Exception):
                out = subprocess.check_output(
                    ["ipconfig", "getifaddr", iface],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                ).strip()
                if out and _is_private_lan_ip(out):
                    return out

    with contextlib.suppress(OSError):
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if isinstance(ip, str) and _is_private_lan_ip(ip):
                return ip

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            return ip if ip and not ip.startswith("127.") else None
    except OSError:
        return None


async def serve_webui(
    cfg: GatewayConfig,
    agent_manager: AgentSessionManager,
    env_file: Path,
    registered_channels: list[str],
) -> None:
    """Run Uvicorn inside the current asyncio loop until cancelled."""
    import uvicorn

    app = create_webui_app(
        cfg=cfg,
        agent_manager=agent_manager,
        env_file=env_file,
        registered_channels=registered_channels,
    )
    uv_config = uvicorn.Config(
        app,
        host=cfg.webui_host,
        port=cfg.webui_port,
        # 访问日志会被日志面板自己的轮询刷屏；排障靠 [stream] 埋点（走 root logger）。
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(uv_config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    if cfg.webui_host == "0.0.0.0":
        lan_ip = _detect_lan_ip()
        lan_hint = f" (LAN: http://{lan_ip}:{cfg.webui_port})" if lan_ip else ""
        logger.info("WebUI started at http://127.0.0.1:%d%s", cfg.webui_port, lan_hint)
    else:
        logger.info("WebUI started at http://%s:%d", cfg.webui_host, cfg.webui_port)
    try:
        await server.serve()
    except asyncio.CancelledError:
        server.should_exit = True
        with contextlib.suppress(Exception):
            await server.shutdown()
        raise
