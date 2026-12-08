import json
import os
import sys
from pathlib import Path

from . import __version__
from .channels.weixin_ilink import load_weixin_credentials
from .config import GatewayConfig
from .core.agent_manager import resolve_agy_binary
from .daemon import get_running_pid


def _mask_secret(val: str) -> str:
    if not val:
        return "(未配置)"
    if len(val) <= 8:
        return "****"
    return f"{val[:4]}...{val[-4:]}"


def run_doctor(cfg: GatewayConfig, env_file: Path) -> int:
    """Run diagnostic checks on runtime, dependencies, channels, and credentials."""
    print(f"AntigravityChatBot v{__version__} 环境诊断\n")
    issues = 0

    py_ok = sys.version_info >= (3, 11)
    print(f"[{'OK' if py_ok else 'ERR'}] Python 版本: {sys.version.split()[0]} (要求 >= 3.11)")
    if not py_ok:
        issues += 1

    print(f"[{'OK' if env_file.is_file() else 'WARN'}] 配置文件: {env_file}")

    if cfg.backend == "cli":
        agy_path = resolve_agy_binary(cfg.agy_bin)
        if agy_path:
            print(f"[OK] agy CLI: {agy_path}")
        else:
            print("[ERR] agy CLI: 未找到 (请运行 install.sh 安装并执行 `agy` 登录)")
            issues += 1
    else:
        try:
            import google.antigravity  # type: ignore[import-not-found]  # noqa: F401

            print("[OK] google-antigravity SDK: 已安装")
        except ImportError:
            print("[ERR] google-antigravity SDK: 未安装")
            issues += 1
        has_key = bool(cfg.gemini_api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_CLOUD_PROJECT"))
        print(f"[{'OK' if has_key else 'WARN'}] SDK 凭据 (GEMINI_API_KEY / GCP Project): {'已配置' if has_key else '未检测到'}")

    if cfg.enable_weixin:
        try:
            import weixin_ilink_client  # type: ignore[import-not-found]  # noqa: F401

            print("[OK] weixin-ilink-client: 已安装")
        except ImportError:
            print("[ERR] weixin-ilink-client: 未安装")
            issues += 1

        has_wx_cred = bool(cfg.weixin_account_id and cfg.weixin_bot_token)
        if not has_wx_cred and cfg.weixin_cred_file.is_file():
            try:
                load_weixin_credentials(cfg.weixin_cred_file)
                has_wx_cred = True
            except Exception as exc:
                print(f"[ERR] 微信凭据文件损坏 ({cfg.weixin_cred_file}): {exc}")
                issues += 1
        print(f"[{'OK' if has_wx_cred else 'ERR'}] 微信 ClawBot 凭据: {'已就绪' if has_wx_cred else '缺失，请运行 login'}")
        if not has_wx_cred:
            issues += 1

    if cfg.enable_telegram:
        try:
            import telegram  # type: ignore[import-not-found]  # noqa: F401

            print("[OK] python-telegram-bot: 已安装")
        except ImportError:
            print("[ERR] python-telegram-bot: 未安装")
            issues += 1
        tg_ok = bool(cfg.telegram_bot_token)
        print(f"[{'OK' if tg_ok else 'ERR'}] Telegram Bot Token: {'已配置' if tg_ok else '未配置'}")
        if not tg_ok:
            issues += 1

    pid = get_running_pid(cfg.data_dir)
    print(f"[INFO] 后台守护进程: {'运行中 (PID=' + str(pid) + ')' if pid else '未运行'}")
    print(f"[INFO] 数据目录: {cfg.data_dir}")

    print(f"\n诊断完成：{'全部正常' if issues == 0 else f'发现 {issues} 项问题'}")
    return 0 if issues == 0 else 1


def show_config(cfg: GatewayConfig, env_file: Path) -> None:
    """Print effective configuration with secrets masked."""
    print(f"配置文件: {env_file} ({'存在' if env_file.is_file() else '未创建，使用默认值'})")
    print(f"后端模式: {cfg.backend}")
    print(f"agy 路径: {cfg.agy_bin}")
    print(f"GEMINI_API_KEY: {_mask_secret(cfg.gemini_api_key or os.getenv('GEMINI_API_KEY', ''))}")
    print(f"默认模型: {cfg.default_model or '(默认)'}")
    print(f"默认工作区: {', '.join(cfg.default_workspaces)}")
    print(f"权限模式: {'读写/命令执行 (rw)' if cfg.enable_capabilities else '只读安全 (ro)'}")
    print(f"允许聊天提权: {cfg.allow_mode_switch}")
    print(f"单轮超时: {cfg.chat_timeout_seconds}s | 空闲回收: {cfg.session_ttl_seconds}s")
    print(f"微信通道: {'启用' if cfg.enable_weixin else '禁用'} | 白名单: {sorted(cfg.allowed_users.get('weixin', set()))}")
    print(
        f"Telegram 通道: {'启用' if cfg.enable_telegram else '禁用'} "
        f"| Token: {_mask_secret(cfg.telegram_bot_token)} "
        f"| 白名单: {sorted(cfg.allowed_users.get('telegram', set()))}"
    )


def manage_sessions(cfg: GatewayConfig, clear: bool = False) -> None:
    """Inspect or clear persisted chat sessions."""
    state_file = cfg.session_state_file
    if clear:
        if state_file.is_file():
            state_file.unlink()
            print(f"已清空持久化会话文件: {state_file}")
        else:
            print("当前没有持久化会话文件。")
        return

    if not state_file.is_file():
        print("暂无持久化会话记录。")
        return

    data = json.loads(state_file.read_text(encoding="utf-8"))
    if not data:
        print("暂无持久化会话记录。")
        return

    print(f"持久化会话列表 ({len(data)} 个):")
    for key, info in data.items():
        model = info.get("model") or "默认"
        conv_id = info.get("conversation_id") or "未分配"
        ws = ", ".join(info.get("workspaces") or [])
        rw = "rw" if info.get("enable_capabilities") else "ro"
        print(f"- {key} | model={model} | mode={rw} | conv={conv_id} | ws={ws}")


async def run_channel_login(
    cfg: GatewayConfig,
    env_file: Path,
    platform: str | None = None,
) -> None:
    """Authenticate or configure credentials for a specific chat channel."""
    from .channels.weixin_ilink import interactive_weixin_login

    target = (platform or "").strip().lower()
    if not target:
        print("请选择要登录/配置凭据的平台：")
        print("  1) weixin   - 微信 ClawBot 扫码登录")
        print("  2) telegram - 配置并验证 Telegram Bot Token")
        choice = input("请输入序号或平台名 [默认: weixin]: ").strip().lower()
        if choice in {"", "1", "weixin"}:
            target = "weixin"
        elif choice in {"2", "telegram", "tg"}:
            target = "telegram"
        else:
            raise ValueError(f"不支持的平台: {choice}")

    if target in {"weixin", "wx"}:
        await interactive_weixin_login(cfg.weixin_cred_file, cfg.weixin_base_url)
        return

    if target in {"telegram", "tg"}:
        token = input("请输入 Telegram Bot Token (从 @BotFather 获取): ").strip()
        if not token:
            raise ValueError("Bot Token 不能为空。")
        import httpx

        async with httpx.AsyncClient(timeout=15.0) as http:
            resp = await http.get(f"https://api.telegram.org/bot{token}/getMe")
            data = resp.json()
            if not resp.is_success or not data.get("ok"):
                raise RuntimeError(f"Telegram Token 验证失败: {data}")
            bot_user = data["result"].get("username", "")
            print(f"验证成功！Bot 用户名: @{bot_user}")

        if env_file.is_file():
            lines = env_file.read_text(encoding="utf-8").splitlines()
            updated = False
            new_lines = []
            for line in lines:
                if line.startswith("TELEGRAM_BOT_TOKEN="):
                    new_lines.append(f"TELEGRAM_BOT_TOKEN={token}")
                    updated = True
                elif line.startswith("ENABLE_TELEGRAM="):
                    new_lines.append("ENABLE_TELEGRAM=true")
                else:
                    new_lines.append(line)
            if not updated:
                new_lines.append(f"TELEGRAM_BOT_TOKEN={token}")
            env_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
            print(f"已更新 {env_file} 中的 TELEGRAM_BOT_TOKEN。")
        return

    raise ValueError(f"不支持的平台: {target}（可选: weixin, telegram）")
