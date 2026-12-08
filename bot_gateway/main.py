import argparse
import asyncio
import contextlib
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
from .daemon import show_logs, show_status, start_daemon, stop_daemon
from .wizard import run_setup_wizard

logger = logging.getLogger("bot_gateway")


def _configure_stdio_utf8() -> None:
    """Ensure Windows consoles handle UTF-8 Chinese logs and QR output cleanly."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(Exception):
                reconfigure(encoding="utf-8", errors="replace")


def _configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    if os.getenv("BOT_DAEMON_CHILD") != "1":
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
    """Cross-platform exclusive file lock to prevent duplicate gateway instances."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fp = lock_path.open("a+", encoding="utf-8")
    locked_win = False
    try:
        if sys.platform == "win32":
            import msvcrt

            fp.seek(0)
            if not fp.read(1):
                fp.write(" ")
                fp.flush()
            fp.seek(0)
            try:
                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
                locked_win = True
            except OSError as exc:
                fp.seek(0)
                existing_pid = fp.read().strip() or "unknown"
                raise RuntimeError(
                    f"网关已在运行中 (PID={existing_pid})，请勿重复启动以免微信长轮询冲突。"
                ) from exc
        else:
            import fcntl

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
        if sys.platform == "win32":
            if locked_win:
                import msvcrt

                with contextlib.suppress(Exception):
                    fp.seek(0)
                    msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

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
    _configure_stdio_utf8()

    parser = argparse.ArgumentParser(description="Antigravity Multi-Platform Bot Gateway")
    parser.add_argument(
        "action",
        nargs="?",
        choices=["start", "stop", "restart", "status", "logs"],
        help="Optional daemon management command",
    )
    parser.add_argument(
        "-d",
        "--daemon",
        action="store_true",
        help="Start gateway in background daemon mode",
    )
    parser.add_argument(
        "-f",
        "--follow",
        action="store_true",
        help="Follow log output when running `logs`",
    )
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

    cfg_preview = GatewayConfig.from_env(args.env)
    data_dir = cfg_preview.data_dir

    if args.action == "stop":
        stop_daemon(data_dir)
        return
    if args.action == "status":
        show_status(data_dir)
        return
    if args.action == "logs":
        show_logs(data_dir, follow=args.follow)
        return
    if args.action == "restart":
        stop_daemon(data_dir)
        start_daemon(args.env, data_dir)
        return
    if args.action == "start" or args.daemon:
        start_daemon(args.env, data_dir)
        return

    if args.weixin_login:
        asyncio.run(interactive_weixin_login(cfg_preview.weixin_cred_file, cfg_preview.weixin_base_url))
        return

    if args.setup or not args.env.is_file():
        asyncio.run(run_setup_wizard(args.env, data_dir=data_dir))

    cfg = GatewayConfig.from_env(args.env, override=True)
    _configure_logging(cfg.data_dir / "gateway.log")

    try:
        with _single_instance_lock(cfg.data_dir / "gateway.lock"):
            asyncio.run(_run_gateway(cfg))
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Gateway stopped by user.")


if __name__ == "__main__":
    main()
