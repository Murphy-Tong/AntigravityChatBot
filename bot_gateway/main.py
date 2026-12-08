import argparse
import asyncio
import contextlib
import fcntl
import logging
import os
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .channels.telegram import TelegramChannel
from .channels.weixin_ilink import (
    WeixinIlinkChannel,
    interactive_weixin_login,
    load_weixin_credentials,
)
from .config import GatewayConfig
from .core.agent_manager import AgentSessionManager
from .core.gateway import BotGateway
from .wizard import run_setup_wizard

logger = logging.getLogger("bot_gateway")


def _configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    root_logger.addHandler(stream_handler)

    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


@contextlib.contextmanager
def _single_instance_lock(lock_path: Path):
    """Ensure only one gateway process runs per data_dir to protect iLink long-polling."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fp = lock_path.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            fp.seek(0)
            existing_pid = fp.read().strip() or "unknown"
            raise RuntimeError(
                f"网关已在运行中 (PID={existing_pid})，请勿重复启动以免微信长轮询冲突。"
            ) from exc

        fp.seek(0)
        fp.truncate()
        fp.write(str(os.getpid()))
        fp.flush()
        yield
    finally:
        with contextlib.suppress(Exception):
            fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
        fp.close()


def _build_weixin_channel(cfg: GatewayConfig) -> WeixinIlinkChannel:
    attachments_dir = cfg.data_dir / "attachments" / "weixin"
    if cfg.weixin_account_id and cfg.weixin_bot_token and cfg.weixin_user_id:
        return WeixinIlinkChannel(
            account_id=cfg.weixin_account_id,
            bot_token=cfg.weixin_bot_token,
            user_id=cfg.weixin_user_id,
            state_file=cfg.weixin_state_file,
            base_url=cfg.weixin_base_url,
            attachments_dir=attachments_dir,
        )

    if cfg.weixin_cred_file.is_file():
        creds = load_weixin_credentials(cfg.weixin_cred_file)
        return WeixinIlinkChannel(
            account_id=creds["account_id"],
            bot_token=creds["bot_token"],
            user_id=creds["user_id"],
            state_file=cfg.weixin_state_file,
            base_url=creds["base_url"],
            attachments_dir=attachments_dir,
        )

    raise RuntimeError(
        "Weixin channel is enabled, but no credentials were found. "
        "Run `python -m bot_gateway.main --weixin-login` first or set WEIXIN_* env vars."
    )


async def _run_gateway(cfg: GatewayConfig) -> None:
    agent_manager = AgentSessionManager(
        system_instructions=cfg.system_instructions,
        backend=cfg.backend,
        agy_bin=cfg.agy_bin,
        default_model=cfg.default_model,
        default_workspaces=cfg.default_workspaces,
        enable_capabilities=cfg.enable_capabilities,
        allow_mode_switch=cfg.allow_mode_switch,
        session_ttl_seconds=cfg.session_ttl_seconds,
        chat_timeout_seconds=cfg.chat_timeout_seconds,
        save_dir=cfg.save_dir,
        app_data_dir=cfg.app_data_dir,
        state_file=cfg.session_state_file,
    )
    gateway = BotGateway(
        agent_manager=agent_manager,
        allowed_users=cfg.allowed_users,
        allow_all=cfg.allow_all,
    )

    if cfg.enable_weixin:
        gateway.register_channel(_build_weixin_channel(cfg))

    if cfg.enable_telegram:
        if not cfg.telegram_bot_token:
            raise RuntimeError("ENABLE_TELEGRAM=true, but TELEGRAM_BOT_TOKEN is empty.")
        gateway.register_channel(
            TelegramChannel(
                bot_token=cfg.telegram_bot_token,
                attachments_dir=cfg.data_dir / "attachments" / "telegram",
            )
        )

    loop = asyncio.get_running_loop()
    main_task = asyncio.current_task()

    def _request_shutdown() -> None:
        logger.info("Shutdown signal received, stopping gateway...")
        if main_task is not None:
            main_task.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_shutdown)
        except NotImplementedError:
            pass

    try:
        await gateway.run()
    except asyncio.CancelledError:
        logger.info("Gateway stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity Multi-Platform Bot Gateway")
    parser.add_argument(
        "--env",
        type=Path,
        default=Path("bot_gateway/.env"),
        help="Path to .env config file (default: bot_gateway/.env)",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Run interactive setup wizard before starting the gateway",
    )
    parser.add_argument(
        "--weixin-login",
        action="store_true",
        help="Run interactive Weixin ClawBot QR login and save credentials",
    )
    args = parser.parse_args()

    if args.weixin_login:
        cfg = GatewayConfig.from_env(args.env)
        asyncio.run(interactive_weixin_login(cfg.weixin_cred_file, cfg.weixin_base_url))
        return

    if args.setup or not args.env.is_file():
        asyncio.run(run_setup_wizard(args.env))

    cfg = GatewayConfig.from_env(args.env, override=True)
    _configure_logging(cfg.data_dir / "gateway.log")

    try:
        with _single_instance_lock(cfg.data_dir / "gateway.lock"):
            asyncio.run(_run_gateway(cfg))
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
