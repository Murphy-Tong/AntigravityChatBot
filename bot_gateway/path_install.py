import os
import shlex
import shutil
import sys
from pathlib import Path

RC_START_MARKER = "# >>> AntigravityChatBot PATH >>>"
RC_END_MARKER = "# <<< AntigravityChatBot PATH <<<"


def posix_bin_dir() -> Path:
    return Path.home() / ".local" / "bin"


def windows_bin_dir() -> Path:
    return Path.home() / ".local" / "bin"


def render_posix_wrapper(root_dir: Path) -> str:
    """Render an executable bash wrapper that delegates to <root_dir>/start_bot.sh."""
    launcher = shlex.quote(str((root_dir / "start_bot.sh").resolve()))
    return (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f"exec {launcher} \"$@\"\n"
    )


def render_windows_wrapper(root_dir: Path) -> str:
    """Render a Windows .cmd wrapper that delegates to <root_dir>\\start_bot.bat."""
    launcher = str((root_dir / "start_bot.bat").resolve())
    return (
        "@echo off\r\n"
        f'call "{launcher}" %*\r\n'
    )


def add_path_to_rc_text(existing: str, bin_dir: str) -> tuple[str, bool]:
    """Idempotently append an export PATH block to shell rc content."""
    if RC_START_MARKER in existing or bin_dir in existing:
        return existing, False
    block = (
        f"\n{RC_START_MARKER}\n"
        f'export PATH="{bin_dir}:$PATH"\n'
        f"{RC_END_MARKER}\n"
    )
    return existing + block, True


def remove_path_from_rc_text(existing: str) -> tuple[str, bool]:
    """Remove the managed PATH block from shell rc content."""
    if RC_START_MARKER not in existing:
        return existing, False
    lines = existing.splitlines(keepends=True)
    kept: list[str] = []
    skipping = False
    for line in lines:
        if RC_START_MARKER in line:
            skipping = True
            continue
        if skipping and RC_END_MARKER in line:
            skipping = False
            continue
        if not skipping:
            kept.append(line)
    return "".join(kept), True


def _detect_shell_rc() -> Path:
    shell = os.getenv("SHELL", "")
    if "zsh" in shell:
        return Path.home() / ".zshrc"
    if "bash" in shell:
        bashrc = Path.home() / ".bashrc"
        return bashrc if bashrc.exists() else (Path.home() / ".bash_profile")
    return Path.home() / ".profile"


def _is_in_path(bin_dir: Path) -> bool:
    target = str(bin_dir.resolve())
    for entry in os.getenv("PATH", "").split(os.pathsep):
        if not entry:
            continue
        try:
            if str(Path(entry).expanduser().resolve()) == target:
                return True
        except OSError:
            continue
    return False


def _windows_update_user_path(bin_dir: Path, add: bool) -> bool:
    import ctypes
    import winreg  # type: ignore[import-not-found]

    target = str(bin_dir.resolve())
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        "Environment",
        0,
        winreg.KEY_READ | winreg.KEY_WRITE,
    ) as key:
        try:
            current_val, reg_type = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current_val, reg_type = "", winreg.REG_EXPAND_SZ

        parts = [p for p in current_val.split(";") if p.strip()]
        normalized = [p.rstrip("\\/").lower() for p in parts]
        target_norm = target.rstrip("\\/").lower()

        changed = False
        if add and target_norm not in normalized:
            parts.insert(0, target)
            changed = True
        elif not add and target_norm in normalized:
            parts = [p for p in parts if p.rstrip("\\/").lower() != target_norm]
            changed = True

        if changed:
            winreg.SetValueEx(key, "Path", 0, reg_type, ";".join(parts))
            HWND_BROADCAST = 0xFFFF
            WM_SETTINGCHANGE = 0x001A
            ctypes.windll.user32.SendMessageTimeoutW(
                HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", 0x0002, 2000, None
            )
        return changed


def install_to_path(root_dir: Path | None = None) -> Path:
    """Install the global `agybot` command wrapper and ensure its bin dir is in PATH."""
    project_root = (root_dir or Path.cwd()).resolve()

    if sys.platform == "win32":
        bin_dir = windows_bin_dir()
        bin_dir.mkdir(parents=True, exist_ok=True)
        (bin_dir / "antbot.cmd").unlink(missing_ok=True)
        wrapper = bin_dir / "agybot.cmd"
        wrapper.write_text(render_windows_wrapper(project_root), encoding="utf-8")
        changed = _windows_update_user_path(bin_dir, add=True)
        print(f"已安装全局命令: {wrapper}")
        if changed:
            print(f"已将 {bin_dir} 添加到当前用户 PATH（重开终端后可直接运行 `agybot`）。")
        else:
            print(f"{bin_dir} 已在 PATH 中，可直接使用 `agybot`。")
        return wrapper

    bin_dir = posix_bin_dir()
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / "antbot").unlink(missing_ok=True)
    wrapper = bin_dir / "agybot"
    wrapper.write_text(render_posix_wrapper(project_root), encoding="utf-8")
    wrapper.chmod(0o755)
    print(f"已安装全局命令: {wrapper}")

    if not _is_in_path(bin_dir):
        rc_path = _detect_shell_rc()
        existing = rc_path.read_text(encoding="utf-8") if rc_path.is_file() else ""
        updated, added = add_path_to_rc_text(existing, "$HOME/.local/bin")
        if added:
            rc_path.write_text(updated, encoding="utf-8")
            print(f"已将 ~/.local/bin 写入 {rc_path}，请执行以下命令或重开终端生效：")
            print(f"  source {rc_path}")
        else:
            print(f"~/.local/bin 已配置在 {rc_path} 中，重开终端后即可使用 `agybot`。")
    else:
        print("可在任意目录直接运行 `agybot`（例如 `agybot status`）。")
    return wrapper


def uninstall_from_path() -> None:
    """Remove the `agybot` wrapper and clean up any managed PATH entry."""
    if sys.platform == "win32":
        bin_dir = windows_bin_dir()
        wrapper = bin_dir / "agybot.cmd"
        (bin_dir / "antbot.cmd").unlink(missing_ok=True)
        if wrapper.is_file():
            wrapper.unlink()
            print(f"已移除命令包装脚本: {wrapper}")
        else:
            print("未发现已安装的 agybot.cmd。")
        if _windows_update_user_path(bin_dir, add=False):
            print(f"已从用户 PATH 移除: {bin_dir}")
        return

    wrapper = posix_bin_dir() / "agybot"
    (posix_bin_dir() / "antbot").unlink(missing_ok=True)
    if wrapper.is_file() or wrapper.is_symlink():
        wrapper.unlink()
        print(f"已移除命令包装脚本: {wrapper}")
    else:
        print("未发现已安装的 agybot 命令。")

    rc_path = _detect_shell_rc()
    if rc_path.is_file():
        existing = rc_path.read_text(encoding="utf-8")
        updated, removed = remove_path_from_rc_text(existing)
        if removed:
            rc_path.write_text(updated, encoding="utf-8")
            print(f"已从 {rc_path} 清理 PATH 配置。")


def path_status() -> None:
    """Show whether `agybot` is registered and reachable in PATH."""
    if sys.platform == "win32":
        wrapper = windows_bin_dir() / "agybot.cmd"
        which_path = shutil.which("agybot")
        print(f"包装脚本: {wrapper} ({'存在' if wrapper.is_file() else '未安装'})")
        print(f"PATH 查找结果: {which_path or '未在当前 PATH 中找到'}")
        return

    wrapper = posix_bin_dir() / "agybot"
    which_path = shutil.which("agybot")
    print(f"包装脚本: {wrapper} ({'存在' if wrapper.is_file() else '未安装'})")
    print(f"PATH 查找结果: {which_path or '未在当前 PATH 中找到（若刚安装请先 source ~/.zshrc 或重开终端）'}")
