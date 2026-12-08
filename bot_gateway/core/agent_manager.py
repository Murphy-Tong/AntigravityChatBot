import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from google.antigravity import Agent, CapabilitiesConfig, LocalAgentConfig

logger = logging.getLogger(__name__)

SessionKey = tuple[str, str]

COMMON_MODELS: tuple[str, ...] = (
    "gemini-4-hydrogen",
    "gemini-4-carbon",
    "gemini-3.8-flash",
)


@dataclass
class SessionPreferences:
    """Per-chat overrides for model selection, workspaces, and tool capabilities."""

    model: str | None = None
    workspaces: list[str] = field(default_factory=list)
    enable_capabilities: bool = False


class AgentSessionManager:
    """Manages per-chat Antigravity Agent lifecycles and serializes concurrent turns."""

    def __init__(
        self,
        system_instructions: str = "You are a helpful AI assistant connected via chat.",
        default_model: str | None = None,
        default_workspaces: list[str] | None = None,
        enable_capabilities: bool = False,
        allow_mode_switch: bool = False,
        session_ttl_seconds: int = 3600,
    ) -> None:
        self._system_instructions = system_instructions
        self._default_model = default_model
        self._default_workspaces = list(default_workspaces or [])
        self._default_capabilities = enable_capabilities
        self._allow_mode_switch = allow_mode_switch
        self._session_ttl_seconds = session_ttl_seconds
        self._sessions: dict[SessionKey, Agent] = {}
        self._prefs: dict[SessionKey, SessionPreferences] = {}
        self._locks: dict[SessionKey, asyncio.Lock] = {}
        self._last_active: dict[SessionKey, float] = {}

    @property
    def allow_mode_switch(self) -> bool:
        return self._allow_mode_switch

    def _get_prefs(self, key: SessionKey) -> SessionPreferences:
        prefs = self._prefs.get(key)
        if prefs is None:
            prefs = SessionPreferences(
                model=self._default_model,
                workspaces=list(self._default_workspaces),
                enable_capabilities=self._default_capabilities,
            )
            self._prefs[key] = prefs
        return prefs

    def _build_config(self, prefs: SessionPreferences) -> LocalAgentConfig:
        kwargs: dict[str, Any] = {
            "system_instructions": self._system_instructions,
        }
        if prefs.model:
            kwargs["model"] = prefs.model
        if prefs.workspaces:
            kwargs["workspaces"] = prefs.workspaces
        if prefs.enable_capabilities:
            kwargs["capabilities"] = CapabilitiesConfig()
        return LocalAgentConfig(**kwargs)

    async def _get_or_create_agent(self, key: SessionKey) -> Agent:
        agent = self._sessions.get(key)
        if agent is not None:
            return agent

        prefs = self._get_prefs(key)
        logger.info(
            "Spawning new Antigravity Agent for session %s (model=%s, rw=%s)",
            key,
            prefs.model or "default",
            prefs.enable_capabilities,
        )
        agent = Agent(self._build_config(prefs))
        await agent.__aenter__()
        self._sessions[key] = agent
        return agent

    def _get_lock(self, key: SessionKey) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    async def chat(self, platform: str, chat_id: str, prompt: str) -> str:
        """Send a prompt to the session's Agent and return the complete response text."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            agent = await self._get_or_create_agent(key)
            self._last_active[key] = time.monotonic()
            response = await agent.chat(prompt)
            chunks: list[str] = []
            async for token in response:
                chunks.append(token)
            self._last_active[key] = time.monotonic()
            return "".join(chunks).strip()

    async def reset_session(self, platform: str, chat_id: str) -> bool:
        """Close and remove an existing Agent session while keeping user preferences."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is None:
                return False
            await self._safe_exit(key, agent)
            return True

    async def set_model(self, platform: str, chat_id: str, model: str | None) -> None:
        """Update the model for a chat session and recreate the Agent on the next turn."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.model = model
            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    async def set_capabilities(
        self, platform: str, chat_id: str, enable_capabilities: bool
    ) -> None:
        """Update read-only / read-write mode for a chat session and reset active Agent."""
        key: SessionKey = (platform, chat_id)
        lock = self._get_lock(key)

        async with lock:
            prefs = self._get_prefs(key)
            prefs.enable_capabilities = enable_capabilities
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
            agent = self._sessions.pop(key, None)
            self._last_active.pop(key, None)
            if agent is not None:
                await self._safe_exit(key, agent)

    def get_session_status(self, platform: str, chat_id: str) -> dict[str, Any]:
        """Return a snapshot of the session's active state and preferences."""
        key: SessionKey = (platform, chat_id)
        prefs = self._get_prefs(key)
        return {
            "active": key in self._sessions,
            "model": prefs.model or "SDK 默认",
            "workspaces": prefs.workspaces,
            "capabilities": prefs.enable_capabilities,
            "total_active_sessions": len(self._sessions),
            "ttl_seconds": self._session_ttl_seconds,
        }

    async def evict_idle_sessions(self) -> int:
        """Close sessions that have been idle longer than session_ttl_seconds."""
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
        """Gracefully shut down all active Agent instances."""
        for key, agent in list(self._sessions.items()):
            await self._safe_exit(key, agent)
        self._sessions.clear()
        self._last_active.clear()

    @staticmethod
    async def _safe_exit(key: SessionKey, agent: Optional[Agent]) -> None:
        if agent is None:
            return
        try:
            await agent.__aexit__(None, None, None)
            logger.info("Closed Antigravity Agent for session %s", key)
        except Exception:
            logger.exception("Failed to close Agent cleanly for session %s", key)
