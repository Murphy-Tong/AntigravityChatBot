import os
import plistlib
import subprocess
import sys
from pathlib import Path

from .daemon import get_running_pid, stop_daemon

MAC_LABEL = "com.antigravity.chatbot"
LINUX_SERVICE = "antigravity-chatbot.service"
WIN_STARTUP_VBS = "AntigravityChatBot.vbs"


def _effective_path_env() -> str:
    extra = [
        str(Path.home() / ".local" / "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
    ]
    current = os.getenv("PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    for item in extra:
        if item not in parts:
            parts.append(item)
    return os.pathsep.join(parts)


def render_launchd_plist(
    python_bin: Path,
    work_dir: Path,
    env_file: Path,
    log_file: Path,
) -> bytes:
    """Build macOS LaunchAgent plist bytes."""
    payload = {
        "Label": MAC_LABEL,
        "ProgramArguments": [
            str(python_bin),
            "-m",
            "bot_gateway.main",
            "--env",
            str(env_file),
        ],
        "WorkingDirectory": str(work_dir),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "StandardOutPath": str(log_file),
        "StandardErrorPath": str(log_file),
        "EnvironmentVariables": {
            "PATH": _effective_path_env(),
            "BOT_DAEMON_CHILD": "1",
        },
    }
    return plistlib.dumps(payload)


def render_systemd_unit(
    python_bin: Path,
    work_dir: Path,
    env_file: Path,
    log_file: Path,
) -> str:
    """Build Linux user systemd service unit content."""
    return (
        "[Unit]\n"
        "Description=AntigravityChatBot Multi-Platform AI Gateway\n"
        "After=network-online.target\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"WorkingDirectory={work_dir}\n"
        f"ExecStart={python_bin} -m bot_gateway.main --env {env_file}\n"
        f"Environment=PATH={_effective_path_env()}\n"
        "Environment=BOT_DAEMON_CHILD=1\n"
        f"StandardOutput=append:{log_file}\n"
        f"StandardError=append:{log_file}\n"
        "Restart=on-failure\n"
        "RestartSec=5\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def render_windows_startup_vbs(work_dir: Path, launcher_bat: Path) -> str:
    """Build Windows Startup VBScript that launches start_bot.bat hidden."""
    escaped_dir = str(work_dir).replace('"', '""')
    escaped_bat = str(launcher_bat).replace('"', '""')
    return (
        'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.CurrentDirectory = "{escaped_dir}"\n'
        f'WshShell.Run """{escaped_bat}"" start", 0, False\n'
    )


def _mac_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"


def _linux_unit_path() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / LINUX_SERVICE


def _win_vbs_path() -> Path:
    appdata = os.getenv("APPDATA")
    base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / WIN_STARTUP_VBS


def enable_autostart(env_file: Path, data_dir: Path) -> None:
    """Register AntigravityChatBot to start automatically at user login."""
    work_dir = Path.cwd().resolve()
    resolved_env = env_file.expanduser().resolve()
    resolved_data = data_dir.expanduser().resolve()
    resolved_data.mkdir(parents=True, exist_ok=True)
    log_file = resolved_data / "gateway.log"
    python_bin = Path(sys.executable).resolve()

    if not resolved_env.is_file():
        raise RuntimeError(
            f"未检测到配置文件 {resolved_env}，请先运行 setup 完成配置后再开启开机自启。"
        )

    if sys.platform == "darwin":
        if get_running_pid(resolved_data) is not None:
            stop_daemon(resolved_data)
        plist_path = _mac_plist_path()
        plist_path.parent.mkdir(parents=True, exist_ok=True)
        plist_path.write_bytes(
            render_launchd_plist(python_bin, work_dir, resolved_env, log_file)
        )
        subprocess.run(
            ["launchctl", "unload", "-w", str(plist_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        res = subprocess.run(
            ["launchctl", "load", "-w", str(plist_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"launchctl load 失败: {res.stderr.strip() or res.stdout.strip()}")
        print(f"已开启 macOS 开机自启（LaunchAgent）: {plist_path}")
        return

    if sys.platform == "win32":
        vbs_path = _win_vbs_path()
        vbs_path.parent.mkdir(parents=True, exist_ok=True)
        launcher_bat = work_dir / "start_bot.bat"
        vbs_path.write_text(
            render_windows_startup_vbs(work_dir, launcher_bat),
            encoding="utf-8",
        )
        print(f"已开启 Windows 开机自启（Startup 静默启动脚本）: {vbs_path}")
        return

    if get_running_pid(resolved_data) is not None:
        stop_daemon(resolved_data)
    unit_path = _linux_unit_path()
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(
        render_systemd_unit(python_bin, work_dir, resolved_env, log_file),
        encoding="utf-8",
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(
        ["systemctl", "--user", "enable", "--now", LINUX_SERVICE],
        check=True,
    )
    print(f"已开启 Linux 开机自启（systemd user）: {unit_path}")


def disable_autostart() -> None:
    """Remove AntigravityChatBot auto-start registration."""
    if sys.platform == "darwin":
        plist_path = _mac_plist_path()
        if plist_path.is_file():
            subprocess.run(
                ["launchctl", "unload", "-w", str(plist_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            plist_path.unlink(missing_ok=True)
            print(f"已关闭 macOS 开机自启并移除: {plist_path}")
        else:
            print("当前未配置 macOS 开机自启。")
        return

    if sys.platform == "win32":
        vbs_path = _win_vbs_path()
        if vbs_path.is_file():
            vbs_path.unlink(missing_ok=True)
            print(f"已关闭 Windows 开机自启并移除: {vbs_path}")
        else:
            print("当前未配置 Windows 开机自启。")
        return

    unit_path = _linux_unit_path()
    if unit_path.is_file():
        subprocess.run(
            ["systemctl", "--user", "disable", "--now", LINUX_SERVICE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        unit_path.unlink(missing_ok=True)
        subprocess.run(
            ["systemctl", "--user", "daemon-reload"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        print(f"已关闭 Linux 开机自启并移除: {unit_path}")
    else:
        print("当前未配置 Linux 开机自启。")


def autostart_status() -> None:
    """Print whether auto-start is currently enabled."""
    if sys.platform == "darwin":
        plist_path = _mac_plist_path()
        enabled = plist_path.is_file()
        print(f"开机自启 (macOS LaunchAgent): {'已开启' if enabled else '未开启'}")
        if enabled:
            print(f"配置文件: {plist_path}")
        return

    if sys.platform == "win32":
        vbs_path = _win_vbs_path()
        enabled = vbs_path.is_file()
        print(f"开机自启 (Windows Startup): {'已开启' if enabled else '未开启'}")
        if enabled:
            print(f"启动脚本: {vbs_path}")
        return

    unit_path = _linux_unit_path()
    enabled = unit_path.is_file()
    print(f"开机自启 (Linux systemd): {'已开启' if enabled else '未开启'}")
    if enabled:
        print(f"Unit 文件: {unit_path}")
