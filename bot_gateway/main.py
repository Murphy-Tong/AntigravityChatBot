import argparse
import asyncio
import contextlib
import logging
import os
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__
from .autostart import autostart_status, disable_autostart, enable_autostart
from .channels.telegram import TelegramChannel
from .channels.weixin_ilink import (
    WeixinIlinkChannel,
    load_weixin_credentials,
)
from .cli_tools import manage_sessions, run_channel_login, run_doctor, show_config
from .config import GatewayConfig
from .core.agent_manager import AgentSessionManager
from .core.gateway import BotGateway
from .daemon import show_logs, show_status, start_daemon, stop_daemon
from .path_install import install_to_path, path_status, uninstall_from_path
from .webui_server import serve_webui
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


async def _run_gateway(cfg: GatewayConfig, args_env: Path) -> None:
    agent_manager = AgentSessionManager(
        system_instructions=cfg.system_instructions,
        backend=cfg.backend,
        agy_bin=cfg.agy_bin,
        default_model=cfg.default_model,
        default_workspaces=cfg.default_workspaces,
        enable_capabilities=cfg.enable_capabilities,
        permission_mode=cfg.permission_mode,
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

    tasks: list[asyncio.Task[Any]] = [asyncio.create_task(gateway.run())]
    if cfg.enable_webui:
        tasks.append(
            asyncio.create_task(
                serve_webui(
                    cfg=cfg,
                    agent_manager=agent_manager,
                    env_file=args_env,
                    registered_channels=list(gateway._channels.keys()),
                )
            )
        )

    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        logger.info("Gateway stopped.")


def main() -> None:
    _configure_stdio_utf8()

    parser = argparse.ArgumentParser(
        prog="agybot",
        description="AntigravityChatBot — 高可用多平台 AI 网关 (微信 & Telegram)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "常用子命令:\n"
            "  start          后台守护启动网关\n"
            "  stop           停止后台网关\n"
            "  restart        后台重启网关\n"
            "  status         查看网关运行状态与 PID\n"
            "  logs           查看日志（支持 -n 行数，-f 实时跟踪）\n"
            "  doctor         检查运行环境、依赖、凭据与配置\n"
            "  config         查看当前生效配置（敏感信息自动脱敏）\n"
            "  sessions       查看持久化会话（加 --clear 可清空）\n"
            "  setup          运行交互式配置向导\n"
            "  login [平台]   登录或配置平台凭据（支持 weixin / telegram）\n"
            "  autostart      开机自启管理（enable / disable / status）\n"
            "  path           全局 PATH 注册（install / uninstall / status）\n"
            "  test           运行单元测试套件\n"
        ),
    )
    parser.add_argument(
        "action",
        nargs="?",
        choices=[
            "start",
            "stop",
            "restart",
            "status",
            "logs",
            "doctor",
            "config",
            "sessions",
            "setup",
            "login",
            "autostart",
            "path",
            "test",
        ],
        help="可选子命令（省略则直接前台运行）",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="可选子命令参数（例如 `login weixin` 或 `login telegram`）",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-d",
        "--daemon",
        action="store_true",
        help="后台守护模式启动网关",
    )
    parser.add_argument(
        "-f",
        "--follow",
        action="store_true",
        help="搭配 `logs` 实时跟踪日志输出",
    )
    parser.add_argument(
        "-n",
        "--lines",
        type=int,
        default=80,
        help="搭配 `logs` 指定显示最近多少行（默认 80）",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="搭配 `sessions` 清空持久化会话记录",
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=Path("bot_gateway/.env"),
        help=".env 配置文件路径（默认: bot_gateway/.env）",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="启动前运行交互式配置向导",
    )
    parser.add_argument(
        "--weixin-login",
        action="store_true",
        help="仅执行微信 ClawBot 扫码登录",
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
        show_logs(data_dir, lines=args.lines, follow=args.follow)
        return
    if args.action == "restart":
        stop_daemon(data_dir)
        start_daemon(args.env, data_dir)
        return
    if args.action == "start" or args.daemon:
        start_daemon(args.env, data_dir)
        return
    if args.action == "doctor":
        sys.exit(run_doctor(cfg_preview, args.env))
    if args.action == "config":
        show_config(cfg_preview, args.env)
        return
    if args.action == "sessions":
        manage_sessions(cfg_preview, clear=args.clear)
        return
    if args.action == "autostart":
        sub = (args.target or "status").strip().lower()
        if sub == "enable":
            try:
                enable_autostart(args.env, data_dir)
            except RuntimeError as exc:
                print(exc)
                sys.exit(1)
        elif sub == "disable":
            disable_autostart()
        elif sub == "status":
            autostart_status()
        else:
            print(f"未知 autostart 子命令: {sub}（可选: enable / disable / status）")
            sys.exit(1)
        return
    if args.action == "path":
        sub = (args.target or "status").strip().lower()
        if sub in {"install", "enable"}:
            install_to_path()
        elif sub in {"uninstall", "disable", "remove"}:
            uninstall_from_path()
        elif sub == "status":
            path_status()
        else:
            print(f"未知 path 子命令: {sub}（可选: install / uninstall / status）")
            sys.exit(1)
        return
    if args.action == "test":
        import unittest

        suite = unittest.defaultTestLoader.discover("tests")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)

    if args.weixin_login:
        asyncio.run(run_channel_login(cfg_preview, args.env, platform="weixin"))
        return
    if args.action == "login":
        asyncio.run(run_channel_login(cfg_preview, args.env, platform=args.target))
        return

    if args.setup or args.action == "setup" or not args.env.is_file():
        asyncio.run(run_setup_wizard(args.env, data_dir=data_dir))
        if args.action == "setup":
            return

    cfg = GatewayConfig.from_env(args.env, override=True)
    _configure_logging(cfg.data_dir / "gateway.log")

    try:
        with _single_instance_lock(cfg.data_dir / "gateway.lock"):
            asyncio.run(_run_gateway(cfg, args.env))
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Gateway stopped by user.")


if __name__ == "__main__":
    main()
