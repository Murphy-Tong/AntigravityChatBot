import os
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_DATA_DIR = Path("bot_gateway/data")


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                STILL_ACTIVE = 259
                return exit_code.value == STILL_ACTIVE
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read_pid(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        raw = path.read_text(encoding="utf-8").strip()
        return int(raw) if raw else None
    except (ValueError, OSError):
        return None


def get_running_pid(data_dir: Path = DEFAULT_DATA_DIR) -> int | None:
    """Return the PID of the running gateway process if alive."""
    for candidate in (data_dir / "gateway.pid", data_dir / "gateway.lock"):
        pid = _read_pid(candidate)
        if pid is not None and _is_pid_running(pid):
            return pid
    return None


def start_daemon(
    env_file: Path = Path("bot_gateway/.env"),
    data_dir: Path = DEFAULT_DATA_DIR,
) -> int:
    """Start the gateway in background detached mode across Windows/macOS/Linux."""
    if not env_file.is_file():
        launcher = "start_bot.bat" if sys.platform == "win32" else "./start_bot.sh"
        print(f"未检测到配置文件 {env_file}，请先在前台运行一次完成引导配置：")
        print(f"  {launcher} --setup")
        raise SystemExit(1)

    existing = get_running_pid(data_dir)
    if existing is not None:
        print(f"网关已在后台运行中 (PID={existing})。")
        return existing

    data_dir.mkdir(parents=True, exist_ok=True)
    pid_file = data_dir / "gateway.pid"
    log_file = data_dir / "gateway.log"

    cmd = [sys.executable, "-m", "bot_gateway.main", "--env", str(env_file)]
    child_env = os.environ.copy()
    child_env["BOT_DAEMON_CHILD"] = "1"
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "env": child_env,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )
    else:
        kwargs["start_new_session"] = True

    with log_file.open("ab") as log_fp:
        proc = subprocess.Popen(cmd, stdout=log_fp, stderr=log_fp, **kwargs)  # type: ignore[arg-type]

    pid_file.write_text(str(proc.pid), encoding="utf-8")
    time.sleep(1.0)

    if proc.poll() is None and _is_pid_running(proc.pid):
        launcher = "start_bot.bat" if sys.platform == "win32" else "./start_bot.sh"
        print(f"网关已在后台启动 (PID={proc.pid})。")
        if os.getenv("ENABLE_WEBUI", "true").strip().lower() not in {"0", "false", "no", "off"}:
            port = os.getenv("WEBUI_PORT", "8787").strip() or "8787"
            print(f"  WebUI 本机: http://127.0.0.1:{port}")
            try:
                from .webui_server import _detect_lan_ip

                lan_ip = _detect_lan_ip()
                if lan_ip:
                    print(f"  WebUI 局域网: http://{lan_ip}:{port}")
            except Exception:
                pass
        print(f"  查看状态: {launcher} status")
        print(f"  实时日志: {launcher} logs -f")
        print(f"  停止服务: {launcher} stop")
        return proc.pid

    pid_file.unlink(missing_ok=True)
    print("后台启动失败，最近日志如下：")
    show_logs(data_dir, lines=30, follow=False)
    raise SystemExit(1)


def stop_daemon(data_dir: Path = DEFAULT_DATA_DIR) -> None:
    """Stop the background gateway process gracefully."""
    pid_file = data_dir / "gateway.pid"
    pid = get_running_pid(data_dir)
    if pid is None:
        pid_file.unlink(missing_ok=True)
        print("网关当前未在运行。")
        return

    print(f"正在停止网关进程 (PID={pid})...")
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

    for _ in range(40):
        if not _is_pid_running(pid):
            pid_file.unlink(missing_ok=True)
            print("网关已停止。")
            return
        time.sleep(0.25)

    print(f"进程未响应温和退出，强制终止 (PID={pid})...")
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        import signal

        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    pid_file.unlink(missing_ok=True)


def show_status(data_dir: Path = DEFAULT_DATA_DIR) -> None:
    pid = get_running_pid(data_dir)
    if pid is not None:
        print(f"网关运行中 (PID={pid})")
        print(f"日志文件: {data_dir / 'gateway.log'}")
    else:
        print("网关未运行。")


def show_logs(
    data_dir: Path = DEFAULT_DATA_DIR,
    lines: int = 80,
    follow: bool = False,
) -> None:
    log_file = data_dir / "gateway.log"
    if not log_file.is_file():
        print(f"暂无日志文件 ({log_file})。")
        return

    content = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in content[-lines:]:
        print(line)

    if not follow:
        return

    try:
        with log_file.open("r", encoding="utf-8", errors="replace") as fp:
            fp.seek(0, os.SEEK_END)
            while True:
                line = fp.readline()
                if line:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                else:
                    time.sleep(0.3)
    except KeyboardInterrupt:
        pass
