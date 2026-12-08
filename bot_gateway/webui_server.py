import asyncio
import contextlib
import json
import logging
import os
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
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

logger = logging.getLogger(__name__)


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
    channels_list = list(registered_channels or [])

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

    async def api_chat_stream(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        body = await request.json()
        prompt = str(body.get("prompt") or "").strip()
        chat_id = str(body.get("chat_id") or "webui").strip() or "webui"
        if not prompt:
            return JSONResponse({"error": "prompt cannot be empty"}, status_code=400)

        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _on_progress(accumulated: str, status_note: str) -> None:
            await queue.put(
                {
                    "event": "progress",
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
                    on_progress=_on_progress,
                )
                status = agent_manager.get_session_status("web", chat_id)
                await queue.put(
                    {
                        "event": "done",
                        "data": json.dumps(
                            {
                                "reply": reply,
                                "conversation_id": status.get("conversation_id") or "",
                            },
                            ensure_ascii=False,
                        ),
                    }
                )
                return reply
            except asyncio.CancelledError:
                await queue.put(
                    {
                        "event": "error",
                        "data": json.dumps({"message": "任务已中断"}, ensure_ascii=False),
                    }
                )
                raise
            except Exception as exc:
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

        async def _event_gen():
            try:
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    yield item
            finally:
                if not task.done():
                    task.cancel()

        return EventSourceResponse(_event_gen())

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

    async def api_logs(request: Request) -> Response:
        if not _is_authorized(request):
            return _unauthorized()
        lines_count = min(500, max(10, int(request.query_params.get("lines", "120"))))
        log_file = cfg.data_dir / "gateway.log"
        if not log_file.is_file():
            return JSONResponse({"lines": []})
        raw_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        return JSONResponse({"lines": raw_lines[-lines_count:]})

    routes: list[Any] = [
        Route("/api/overview", api_overview, methods=["GET"]),
        Route("/api/sessions", api_sessions, methods=["GET"]),
        Route("/api/sessions/{platform}/{chat_id}/config", api_update_session, methods=["POST"]),
        Route("/api/config", api_update_global_config, methods=["POST"]),
        Route("/api/chat/stream", api_chat_stream, methods=["POST"]),
        Route("/api/chat/stop", api_chat_stop, methods=["POST"]),
        Route("/api/logs", api_logs, methods=["GET"]),
    ]

    static_root = dist_dir or (Path(__file__).resolve().parent.parent / "webui" / "dist")
    if static_root.is_dir():
        routes.append(Mount("/", app=StaticFiles(directory=str(static_root), html=True), name="spa"))

    app = Starlette(routes=routes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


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
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(uv_config)
    # Disable uvicorn's own signal handlers so BotGateway manages shutdown cleanly
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    logger.info("WebUI started at http://%s:%d", cfg.webui_host, cfg.webui_port)
    try:
        await server.serve()
    except asyncio.CancelledError:
        server.should_exit = True
        with contextlib.suppress(Exception):
            await server.shutdown()
        raise
