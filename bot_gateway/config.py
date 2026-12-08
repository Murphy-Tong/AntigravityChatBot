import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(env_path: Path, override: bool = False) -> None:
    """Load simple KEY=VALUE pairs from a .env file without external dependencies."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", maxsplit=1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if override:
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_set(name: str) -> set[str]:
    val = os.getenv(name, "")
    return {item.strip() for item in val.split(",") if item.strip()}


def _env_list(name: str) -> list[str]:
    val = os.getenv(name, "")
    return [item.strip() for item in val.split(",") if item.strip()]


@dataclass(frozen=True)
class GatewayConfig:
    """Unified runtime configuration for all channels and Antigravity Agent."""

    data_dir: Path
    backend: str
    agy_bin: str
    gemini_api_key: str
    save_dir: Path | None
    app_data_dir: Path
    session_state_file: Path
    system_instructions: str
    agent_name: str
    default_model: str | None
    default_workspaces: list[str]
    permission_mode: str
    enable_capabilities: bool
    allow_mode_switch: bool
    session_ttl_seconds: int
    chat_timeout_seconds: int
    allow_all: bool
    enable_webui: bool
    webui_host: str
    webui_port: int
    webui_token: str

    # Weixin (iLink / ClawBot)
    enable_weixin: bool
    weixin_cred_file: Path
    weixin_state_file: Path
    weixin_account_id: str
    weixin_bot_token: str
    weixin_user_id: str
    weixin_base_url: str

    # Telegram
    enable_telegram: bool
    telegram_bot_token: str

    # Per-platform user allowlists
    allowed_users: dict[str, set[str]] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env_file: Path | None = None, override: bool = False) -> "GatewayConfig":
        if env_file is not None:
            _load_dotenv(env_file, override=override)

        data_dir = Path(os.getenv("BOT_DATA_DIR", "bot_gateway/data")).expanduser().resolve()
        raw_save_dir = os.getenv("AGENT_SAVE_DIR", str(data_dir / "sessions")).strip()
        save_dir = Path(raw_save_dir).expanduser().resolve() if raw_save_dir else None
        app_data_dir = Path(
            os.getenv("AGENT_APP_DATA_DIR", str(data_dir / "antigravity"))
        ).expanduser().resolve()

        enable_cap = _env_bool("AGENT_ENABLE_CAPABILITIES", default=False)
        raw_perm = os.getenv("AGENT_PERMISSION_MODE", "").strip().lower()
        if raw_perm in {"ro", "rw", "turbo"}:
            permission_mode = raw_perm
            enable_cap = permission_mode in {"rw", "turbo"}
        else:
            permission_mode = "rw" if enable_cap else "ro"

        return cls(
            data_dir=data_dir,
            backend=os.getenv("AGENT_BACKEND", "cli").strip().lower() or "cli",
            agy_bin=os.getenv("AGY_BIN", "agy").strip() or "agy",
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            save_dir=save_dir,
            app_data_dir=app_data_dir,
            session_state_file=data_dir / "sessions_state.json",
            system_instructions=os.getenv(
                "AGENT_SYSTEM_INSTRUCTIONS",
                "You are an intelligent assistant powered by Antigravity. Reply concisely and clearly.",
            ),
            agent_name=os.getenv("AGENT_NAME", "").strip() or "Assistant",
            default_model=os.getenv("AGENT_MODEL", "").strip() or None,
            default_workspaces=[
                str(Path(p).expanduser().resolve())
                for p in (_env_list("AGENT_WORKSPACES") or [os.getcwd()])
            ],
            permission_mode=permission_mode,
            enable_capabilities=enable_cap,
            allow_mode_switch=_env_bool("AGENT_ALLOW_MODE_SWITCH", default=False),
            session_ttl_seconds=int(os.getenv("AGENT_SESSION_TTL", "3600")),
            chat_timeout_seconds=int(os.getenv("AGENT_CHAT_TIMEOUT", "300")),
            allow_all=_env_bool("BOT_ALLOW_ALL", default=False),
            enable_webui=_env_bool("ENABLE_WEBUI", default=True),
            webui_host=os.getenv("WEBUI_HOST", "0.0.0.0").strip() or "0.0.0.0",
            webui_port=int(os.getenv("WEBUI_PORT", "7878")),
            webui_token=os.getenv("WEBUI_TOKEN", "").strip(),
            enable_weixin=_env_bool("ENABLE_WEIXIN", default=True),
            weixin_cred_file=Path(
                os.getenv("WEIXIN_CRED_FILE", str(data_dir / "weixin_credentials.json"))
            ).expanduser(),
            weixin_state_file=Path(
                os.getenv("WEIXIN_STATE_FILE", str(data_dir / "weixin_state.json"))
            ).expanduser(),
            weixin_account_id=os.getenv("WEIXIN_ACCOUNT_ID", "").strip(),
            weixin_bot_token=os.getenv("WEIXIN_BOT_TOKEN", "").strip(),
            weixin_user_id=os.getenv("WEIXIN_USER_ID", "").strip(),
            weixin_base_url=os.getenv("WEIXIN_BASE_URL", "https://ilinkai.weixin.qq.com").strip(),
            enable_telegram=_env_bool("ENABLE_TELEGRAM", default=False),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            allowed_users={
                "weixin": _env_set("WEIXIN_ALLOWED_USERS"),
                "telegram": _env_set("TELEGRAM_ALLOWED_USERS"),
            },
        )
