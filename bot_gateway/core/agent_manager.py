import asyncio
import contextlib
import json
import logging
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .types import Attachment, AttachmentKind, ProgressCallback

logger = logging.getLogger(__name__)

SessionKey = tuple[str, str]

CLI_COMMON_MODELS: tuple[str, ...] = (
    "Gemini 4 Hydrogen (Medium)",
    "Gemini 4 Carbon (Medium)",
    "Gemini 4 Neon (Medium)",
    "Claude Sonnet 5.5 (Medium)",
    "Claude Opus 5.5 (Medium)",
)

SDK_COMMON_MODELS: tuple[str, ...] = (
    "gemini-4-hydrogen",
    "gemini-4-carbon",
)

SDK_TO_CLI_MODEL_ALIASES: dict[str, str | None] = {
    "gemini-4-hydrogen": "Gemini 4 Hydrogen (Medium)",
    "gemini-4-carbon": "Gemini 4 Carbon (Medium)",
    "gemini-3.8-flash": None,
}


@dataclass
class SessionPreferences:
    """Persisted per-chat preferences and resumable conversation ID."""

    model: str | None = None
    workspaces: list[str] = field(default_factory=list)
    enable_capabilities: bool = False
    permission_mode: str = "ro"
    soul: str | None = None
    conversation_id: str | None = None


def resolve_agy_binary(agy_bin: str = "agy") -> str | None:
    """Locate the Antigravity CLI binary across macOS, Linux, and Windows."""
    found = shutil.which(agy_bin)
    if found:
        return found

    candidates = [agy_bin]
    search_dirs = [Path.home() / ".local" / "bin"]
    if os.name == "nt":
        candidates = [f"{agy_bin}.exe", f"{agy_bin}.cmd", f"{agy_bin}.bat", agy_bin]
        local_appdata = os.getenv("LOCALAPPDATA")
        if local_appdata:
            search_dirs.append(Path(local_appdata) / "agy" / "bin")

    for directory in search_dirs:
        for name in candidates:
            candidate = directory / name
            if candidate.is_file() and (os.name == "nt" or os.access(candidate, os.X_OK)):
                return str(candidate)
    return None


class AgentSessionManager:
    """Manages persistent, self-healing per-chat Antigravity sessions (CLI or SDK backend)."""

    def __init__(
        self,
        system_instructions: str = "You are a helpful AI assistant connected via chat.",
        backend: str = "cli",
        agy_bin: str = "agy",
        default_model: str | None = None,
        default_workspaces: list[str] | None = None,
        enable_capabilities: bool = False,
        permission_mode: str | None = None,
        allow_mode_switch: bool = False,
        session_ttl_seconds: int = 3600,
        chat_timeout_seconds: int = 300,
        save_dir: Path | None = None,
        app_data_dir: Path | None = None,
        state_file: Path | None = None,
    ) -> None:
        self._system_instructions = system_instructions
        self._backend = backend if backend in {"cli", "sdk"} else "cli"
        self._agy_bin = agy_bin
        self._default_model = default_model
        self._default_workspaces = list(default_workspaces or [])
        if permission_mode in {"ro", "rw", "turbo"}:
            self._default_permission_mode = permission_mode
            self._default_capabilities = permission_mode in {"rw", "turbo"}
        else:
            self._default_capabilities = enable_capabilities
            self._default_permission_mode = "rw" if enable_capabilities else "ro"
        self._allow_mode_switch = allow_mode_switch
        self._session_ttl_seconds = session_ttl_seconds
        self._chat_timeout_seconds = chat_timeout_seconds
        self._save_dir = save_dir.resolve() if save_dir is not None else None
        self._app_data_dir = app_data_dir.resolve() if app_data_dir is not None else None
        self._state_file = state_file.resolve() if state_file is not None else None

        if self._save_dir is not None:
            self._save_dir.mkdir(parents=True, exist_ok=True)
        if self._app_data_dir is not None:
            self._app_data_dir.mkdir(parents=True, exist_ok=True)

        self._sessions: dict[SessionKey, Any] = {}
        self._prefs: dict[SessionKey, SessionPreferences] = {}
        self._locks: dict[SessionKey, asyncio.Lock] = {}
        self._last_active: dict[SessionKey, float] = {}

        self._load_state()

    @property
    def allow_mode_switch(self) -> bool:
        return self._allow_mode_switch

    @property
    def backend(self) -> str:
        return self._backend

    @staticmethod
    def _encode_key(key: SessionKey) -> str:
        return f"{key[0]}:{key[1]}"

    @staticmethod
    def _decode_key(raw: str) -> SessionKey | None:
        if ":" not in raw:
            return None
        platform, chat_id = raw.split(":", maxsplit=1)
        return (platform, chat_id)

    def _load_state(self) -> None:
        if self._state_file is None or not self._state_file.is_file():
            return
        try:
            raw = json.loads(self._state_file.read_text(encoding="utf-8"))
        except Exception:
            logger.exception("Failed to load session state file %s; starting fresh.", self._state_file)
            return

        if not isinstance(raw, dict):
            return

        for raw_key, item in raw.items():
            key = self._decode_key(raw_key)
            if key is None or not isinstance(item, dict):
                continue
            saved_ws = list(item.get("workspaces") or self._default_workspaces)
            rw_flag = bool(item.get("enable_capabilities", self._default_capabilities))
            pm = item.get("permission_mode")
            if pm not in {"ro", "rw", "turbo"}:
                pm = self._default_permission_mode if rw_flag == self._default_capabilities else ("rw" if rw_flag else "ro")
            self._prefs[key] = SessionPreferences(
                model=item.get("model"),
                workspaces=saved_ws,
                enable_capabilities=pm in {"rw", "turbo"},
                permission_mode=pm,
                soul=item.get("soul"),
                conversation_id=item.get("conversation_id"),
            )
        logger.info("Loaded %d persisted chat session(s) from %s", len(self._prefs), self._state_file)

    def _save_state(self) -> None:
        if self._state_file is None:
            return
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            self._encode_key(key): asdict(prefs)
            for key, prefs in self._prefs.items()
        }
        tmp_path = self._state_file.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, self._state_file)

    def _get_prefs(self, key: SessionKey) -> SessionPreferences:
        prefs = self._prefs.get(key)
        if prefs is None:
            prefs = SessionPreferences(
                model=self._default_model,
                workspaces=list(self._default_workspaces),
                enable_capabilities=self._default_capabilities,
                permission_mode=self._default_permission_mode,
            )
            self._prefs[key] = prefs
        return prefs

    def _get_lock(self, key: SessionKey) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def is_busy(self, platform: str, chat_id: str) -> bool:
        """Return True if the specified chat currently has an in-flight turn."""
        lock = self._locks.get((platform, chat_id))
        return lock is not None and lock.locked()

    # ------------------------------------------------------------------
    # SDK backend helpers
    # ------------------------------------------------------------------
    def _build_sdk_config(self, prefs: SessionPreferences) -> Any:
        import google.antigravity as ag_sdk
        from google.antigravity import CapabilitiesConfig, LocalAgentConfig

        kwargs: dict[str, Any] = {
            "system_instructions": prefs.soul or self._system_instructions,
        }
        if prefs.model:
            kwargs["model"] = prefs.model
        if prefs.workspaces:
            kwargs["workspaces"] = prefs.workspaces
        if prefs.enable_capabilities:
            kwargs["capabilities"] = CapabilitiesConfig()
        if self._save_dir is not None:
            kwargs["save_dir"] = str(self._save_dir)
        if self._app_data_dir is not None:
            kwargs["app_data_dir"] = str(self._app_data_dir)
        if self._save_dir is not None and prefs.conversation_id:
            kwargs["conversation_id"] = prefs.conversation_id
            sdk_types = getattr(ag_sdk, "types", None)
            cont_mode = getattr(sdk_types, "SessionContinuationMode", None)
            if cont_mode is not None and hasattr(cont_mode, "CREATE_OR_RESUME"):
                kwargs["session_continuation_mode"] = cont_mode.CREATE_OR_RESUME
        return LocalAgentConfig(**kwargs)

    async def _get_or_create_sdk_agent(self, key: SessionKey) -> Any:
        from google.antigravity import Agent

        agent = self._sessions.get(key)
        if agent is not None:
            return agent

        prefs = self._get_prefs(key)
        resuming = bool(self._save_dir and prefs.conversation_id)
        logger.info(
            "%s Antigravity SDK Agent for session %s (model=%s, rw=%s, conv_id=%s)",
            "Resuming" if resuming else "Spawning",
            key,
            prefs.model or "default",
            prefs.enable_capabilities,
            prefs.conversation_id or "new",
        )

        agent = Agent(self._build_sdk_config(prefs))
        try:
            await agent.__aenter__()
        except Exception:
            if not resuming:
                raise
            logger.warning(
                "Failed to resume conversation %s for %s; falling back to fresh session.",
                prefs.conversation_id,
                key,
                exc_info=True,
            )
            prefs.conversation_id = None
            self._save_state()
            agent = Agent(self._build_sdk_config(prefs))
            await agent.__aenter__()

        self._sessions[key] = agent
        return agent

    def _build_sdk_payload(
        self, prompt: str, attachments: tuple[Attachment, ...]
    ) -> Any:
        if not attachments:
            return prompt

        import google.antigravity as ag_sdk

        sdk_types = getattr(ag_sdk, "types", None)
        image_cls = getattr(sdk_types, "Image", None)
        parts: list[Any] = []
        extra_notes: list[str] = []

        for att in attachments:
            if att.kind == AttachmentKind.IMAGE and image_cls is not None:
                from_file = getattr(image_cls, "from_file", None)
                if callable(from_file):
                    try:
                        parts.append(from_file(str(att.path)))
                        extra_notes.append(f"[图片: {att.filename} ({att.path})]")
                        continue
                    except Exception:
                        logger.warning("Failed to load image %s via SDK types.Image", att.path)
            extra_notes.append(f"[附件({att.kind.value}): {att.filename} -> {att.path}]")

        text_body = prompt.strip() or "请查看并分析我发送的附件。"
        if extra_notes:
            text_body = f"{text_body}\n\n" + "\n".join(extra_notes)

        if parts:
            return [text_body, *parts]
        return text_body

    def _sync_sdk_conversation_id(self, key: SessionKey, agent: Any) -> None:
        conv_id = getattr(agent, "conversation_id", None)
        if not conv_id:
            conv = getattr(agent, "conversation", None)
            conv_id = getattr(conv, "conversation_id", None)
        if not isinstance(conv_id, str) or not conv_id:
            return

        prefs = self._get_prefs(key)
        if prefs.conversation_id != conv_id:
            prefs.conversation_id = conv_id
            self._save_state()

    async def _run_sdk_turn(
        self,
        key: SessionKey,
        prompt: str,
        attachments: tuple[Attachment, ...],
        on_progress: ProgressCallback | None = None,
    ) -> str:
        payload = self._build_sdk_payload(prompt, attachments)
        agent = await self._get_or_create_sdk_agent(key)

        async def _exec() -> str:
            response = await agent.chat(payload)
            chunks: list[str] = []
            last_emit = 0.0

            async def _watch_tools() -> None:
                tool_stream = getattr(response, "tool_calls", None)
                if tool_stream is None or on_progress is None:
                    return
                try:
                    async for call in tool_stream:
                        name = getattr(call, "name", "tool")
                        await on_progress("".join(chunks), f"🔧 正在调用: {name}")
                except Exception:
                    pass

            tool_task = (
                asyncio.create_task(_watch_tools())
                if on_progress is not None
                else None
            )
            try:
                async for token in response:
                    chunks.append(token)
                    if on_progress is not None:
                        now = time.monotonic()
                        if now - last_emit >= 0.6:
                            last_emit = now
                            await on_progress("".join(chunks), "")
            finally:
                if tool_task is not None:
                    tool_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await tool_task

            return "".join(chunks).strip()

        try:
            if self._chat_timeout_seconds > 0:
                result = await asyncio.wait_for(_exec(), timeout=self._chat_timeout_seconds)
            else:
                result = await _exec()
        except (Exception, asyncio.CancelledError):
            broken = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            await self._safe_exit(key, broken)
            raise

        self._sync_sdk_conversation_id(key, agent)
        return result

    # ------------------------------------------------------------------
    # agy CLI backend helpers (uses local Antigravity OAuth subscription)
    # ------------------------------------------------------------------
    def _build_cli_prompt(
        self,
        prefs: SessionPreferences,
        prompt: str,
        attachments: tuple[Attachment, ...],
    ) -> str:
        text_body = prompt.strip() or "请查看并分析我发送的附件。"
        if attachments:
            notes = [
                f"[附件({att.kind.value}): {att.filename} -> {att.path}]"
                for att in attachments
            ]
            text_body = f"{text_body}\n\n" + "\n".join(notes)

        effective_soul = (prefs.soul or self._system_instructions or "").strip()
        if not prefs.conversation_id and effective_soul:
            text_body = (
                "[系统人设 / Soul（本次对话最高优先级覆盖通用语气与默认助手风格）]\n"
                f"{effective_soul}\n\n"
                f"[用户消息]\n{text_body}"
            )
        return text_body

    @staticmethod
    def _parse_cli_output(raw_stdout: str) -> tuple[str, str | None]:
        stripped = raw_stdout.strip()
        if not stripped:
            return "", None
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            return stripped, None

        if isinstance(data, dict):
            result_obj = data.get("result") if isinstance(data.get("result"), dict) else {}
            conv_id = (
                data.get("conversation_id")
                or data.get("session_id")
                or result_obj.get("conversation_id")
            )
            for container in (data, result_obj):
                for field_name in ("response", "text", "result", "content", "message"):
                    val = container.get(field_name)
                    if isinstance(val, str) and val.strip():
                        return val.strip(), str(conv_id) if conv_id else None
            return json.dumps(data, ensure_ascii=False, indent=2), (
                str(conv_id) if conv_id else None
            )
        return stripped, None

    @staticmethod
    def _extract_stream_event(line: str) -> tuple[str, str | None, str | None, bool]:
        """Parse one NDJSON line from agy stream-json into (text, tool_note, conv_id, is_final)."""
        stripped = line.strip()
        if not stripped:
            return "", None, None, False
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            return stripped + "\n", None, None, False

        if not isinstance(data, dict):
            return "", None, None, False

        ev_type = str(data.get("type") or data.get("event") or "").lower()
        step_obj = data.get("step_update") if isinstance(data.get("step_update"), dict) else {}
        result_obj = data.get("result") if isinstance(data.get("result"), dict) else {}

        conv_id = (
            data.get("conversation_id")
            or data.get("session_id")
            or step_obj.get("conversation_id")
            or result_obj.get("conversation_id")
        )
        conv_str = str(conv_id) if conv_id else None

        # Tool / step progress detection
        tool_note: str | None = None
        tool_name = (
            data.get("tool_name")
            or data.get("tool")
            or step_obj.get("tool_name")
            or (data.get("name") if "tool" in ev_type or "call" in ev_type else None)
        )
        if tool_name:
            tool_note = f"🔧 正在调用: {tool_name}"
        elif ev_type == "step_update":
            step_type = str(step_obj.get("step_type") or "")
            state = str(step_obj.get("state") or "").upper()
            if (
                step_type
                and step_type not in {"user_input", "agent_response", "thinking"}
                and state == "ACTIVE"
            ):
                tool_note = f"🔧 正在执行: {step_type}"

        is_final = ev_type in {"result", "done", "final", "complete"}
        for container in (step_obj, result_obj, data):
            for field_name in (
                "text_delta",
                "delta",
                "text",
                "response",
                "result",
                "content",
                "message",
            ):
                val = container.get(field_name)
                if isinstance(val, str) and val:
                    return val, tool_note, conv_str, is_final

        return "", tool_note, conv_str, is_final

    async def _invoke_agy(
        self,
        prefs: SessionPreferences,
        prompt_text: str,
        on_progress: ProgressCallback | None = None,
    ) -> tuple[int, str, str, str | None]:
        agy_path = resolve_agy_binary(self._agy_bin)
        if not agy_path:
            raise RuntimeError(
                "未找到 `agy` CLI。请先运行安装命令：\n"
                "curl -fsSL https://antigravity.google/cli/install.sh | bash\n"
                "安装后在终端运行一次 `agy` 完成 Google 账号登录即可（无需 GEMINI_API_KEY）。"
            )

        output_fmt = "stream-json" if on_progress is not None else "json"
        cmd = [agy_path, "--output-format", output_fmt]
        if prefs.permission_mode == "turbo":
            cmd.append("--dangerously-skip-permissions")
        elif prefs.permission_mode == "rw":
            cmd.extend(["--mode", "auto"])
        else:
            cmd.extend(["--mode", "plan"])
        if prefs.conversation_id:
            cmd.extend(["-r", prefs.conversation_id])
        cli_model = (
            SDK_TO_CLI_MODEL_ALIASES.get(prefs.model, prefs.model)
            if prefs.model
            else None
        )
        if cli_model:
            cmd.extend(["--model", cli_model])
        cmd.extend(["-p", prompt_text])

        cwd: str | None = None
        if prefs.workspaces:
            candidate = Path(prefs.workspaces[0])
            if not candidate.exists():
                try:
                    candidate.mkdir(parents=True, exist_ok=True)
                    logger.info("Created missing workspace directory: %s", candidate)
                except OSError:
                    logger.warning(
                        "Failed to create workspace %s; falling back to %s",
                        candidate,
                        os.getcwd(),
                        exc_info=True,
                    )
            if candidate.is_dir():
                cwd = str(candidate)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
        )

        async def _communicate_stream() -> tuple[int, str, str, str | None]:
            if on_progress is None or proc.stdout is None or proc.stderr is None:
                stdout_b, stderr_b = await proc.communicate()
                text, conv_id = self._parse_cli_output(
                    stdout_b.decode("utf-8", errors="replace")
                )
                return (
                    proc.returncode or 0,
                    text,
                    stderr_b.decode("utf-8", errors="replace"),
                    conv_id,
                )

            stderr_task = asyncio.create_task(proc.stderr.read())
            deltas: list[str] = []
            final_text: str | None = None
            conv_id: str | None = None
            last_emit = 0.0

            while True:
                raw_line = await proc.stdout.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace")
                text_part, tool_note, ev_conv, is_final = self._extract_stream_event(line)
                if ev_conv:
                    conv_id = ev_conv
                if is_final and text_part:
                    final_text = text_part.strip()
                elif text_part:
                    deltas.append(text_part)

                now = time.monotonic()
                if tool_note or (text_part and now - last_emit >= 0.6):
                    last_emit = now
                    preview = final_text or "".join(deltas).strip()
                    await on_progress(preview, tool_note or "")

            await proc.wait()
            stderr_b = await stderr_task
            assembled = final_text if final_text is not None else "".join(deltas).strip()
            return (
                proc.returncode or 0,
                assembled,
                stderr_b.decode("utf-8", errors="replace"),
                conv_id,
            )

        try:
            if self._chat_timeout_seconds > 0:
                return await asyncio.wait_for(
                    _communicate_stream(), timeout=self._chat_timeout_seconds
                )
            return await _communicate_stream()
        except (asyncio.CancelledError, asyncio.TimeoutError):
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
            raise

    async def _run_cli_turn(
        self,
        key: SessionKey,
        prompt: str,
        attachments: tuple[Attachment, ...],
        on_progress: ProgressCallback | None = None,
    ) -> str:
        prefs = self._get_prefs(key)
        prompt_text = self._build_cli_prompt(prefs, prompt, attachments)
        resuming = bool(prefs.conversation_id)

        rc, reply_text, stderr_text, new_conv_id = await self._invoke_agy(
            prefs, prompt_text, on_progress=on_progress
        )
        if rc != 0 and resuming:
            logger.warning(
                "agy resume failed for %s (conv_id=%s): %s; retrying fresh session.",
                key,
                prefs.conversation_id,
                stderr_text.strip(),
            )
            prefs.conversation_id = None
            self._save_state()
            rc, reply_text, stderr_text, new_conv_id = await self._invoke_agy(
                prefs, prompt_text, on_progress=on_progress
            )

        if rc != 0:
            err = stderr_text.strip() or reply_text.strip() or f"exit code {rc}"
            raise RuntimeError(f"agy CLI 执行失败：{err}")

        if new_conv_id and prefs.conversation_id != new_conv_id:
            prefs.conversation_id = new_conv_id
            self._save_state()
        return reply_text

    # ------------------------------------------------------------------
    # Public lifecycle API
    # ------------------------------------------------------------------
    async def chat(
        self,
        platform: str,
        chat_id: str,
        prompt: str,
        attachments: tuple[Attachment, ...] = (),
        on_progress: ProgressCallback | None = None,
    ) -> str:
        """Send a prompt (with optional attachments and streaming progress) via backend."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            self._last_active[key] = time.monotonic()
            if self._backend == "sdk":
                result = await self._run_sdk_turn(
                    key, prompt, attachments, on_progress=on_progress
                )
            else:
                result = await self._run_cli_turn(
                    key, prompt, attachments, on_progress=on_progress
                )
            self._last_active[key] = time.monotonic()
            return result

    async def reset_session(self, platform: str, chat_id: str) -> bool:
        """Close the active Agent and clear saved conversation_id to start fresh."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            had_saved = prefs.conversation_id is not None
            prefs.conversation_id = None
            self._save_state()

            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)
                return True
            return had_saved

    async def set_model(self, platform: str, chat_id: str, model: str | None) -> None:
        """Update the model for a chat session and reset active Agent + conversation."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.model = model
            prefs.conversation_id = None
            self._save_state()

            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    async def set_capabilities(
        self, platform: str, chat_id: str, enable_capabilities: bool
    ) -> None:
        """Update read-only / read-write mode for a chat session and reset active Agent."""
        await self.set_permission_mode(
            platform, chat_id, "rw" if enable_capabilities else "ro"
        )

    async def set_permission_mode(
        self, platform: str, chat_id: str, permission_mode: str
    ) -> None:
        """Update permission mode (ro / rw / turbo) for a chat session and reset Agent."""
        if permission_mode not in {"ro", "rw", "turbo"}:
            raise ValueError(f"Invalid permission_mode: {permission_mode}")
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.permission_mode = permission_mode
            prefs.enable_capabilities = permission_mode in {"rw", "turbo"}
            prefs.conversation_id = None
            self._save_state()

            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    async def set_workspaces(
        self, platform: str, chat_id: str, workspaces: list[str]
    ) -> None:
        """Update workspace paths for a chat session and reset active Agent."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.workspaces = workspaces
            prefs.conversation_id = None
            self._save_state()

            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    async def set_soul(self, platform: str, chat_id: str, soul: str | None) -> None:
        """Update per-chat soul/system persona and reset active Agent + conversation."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.soul = soul
            prefs.conversation_id = None
            self._save_state()

            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    def get_session_status(self, platform: str, chat_id: str) -> dict[str, Any]:
        """Return a snapshot of the session's active state and persisted preferences."""
        key: SessionKey = (platform, chat_id)
        prefs = self._get_prefs(key)
        return {
            "backend": self._backend,
            "active": key in self._sessions or bool(prefs.conversation_id),
            "model": prefs.model or "默认",
            "workspaces": prefs.workspaces,
            "capabilities": prefs.enable_capabilities,
            "permission_mode": prefs.permission_mode,
            "soul": prefs.soul or self._system_instructions,
            "conversation_id": prefs.conversation_id,
            "persistence_enabled": self._backend == "cli" or self._save_dir is not None,
            "total_active_sessions": len(self._sessions),
            "ttl_seconds": self._session_ttl_seconds,
        }

    async def evict_idle_sessions(self) -> int:
        """Close idle in-memory Agents; persisted conversation_id stays intact for resume."""
        if self._session_ttl_seconds <= 0:
            return 0

        now = time.monotonic()
        expired_keys = [
            key
            for key, ts in list(self._last_active.items())
            if now - ts > self._session_ttl_seconds
        ]
        evicted = 0
        for key in expired_keys:
            lock = self._get_lock(key)
            if lock.locked():
                continue
            async with lock:
                last_ts = self._last_active.get(key, 0.0)
                if now - last_ts <= self._session_ttl_seconds:
                    continue
                agent = self._sessions.pop(key, None)
                self._last_active.pop(key, None)
                if agent is not None:
                    await self._safe_exit(key, agent)
                    evicted += 1
        return evicted

    async def close_all(self) -> None:
        """Gracefully shut down all active Agent instances without erasing saved state."""
        self._save_state()
        for key, agent in list(self._sessions.items()):
            await self._safe_exit(key, agent)
        self._sessions.clear()
        self._last_active.clear()

    @staticmethod
    async def _safe_exit(key: SessionKey, agent: Optional[Any]) -> None:
        if agent is None:
            return
        try:
            await agent.__aexit__(None, None, None)
            logger.info("Closed Antigravity Agent for session %s", key)
        except Exception:
            logger.exception("Failed to close Agent cleanly for session %s", key)
