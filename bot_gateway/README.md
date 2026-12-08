# Antigravity Multi-Platform Bot Gateway

基于 **Antigravity Python SDK (`google-antigravity`)** 构建的可扩展多平台聊天机器人网关。

## 架构设计

```text
bot_gateway/
├── core/
│   ├── types.py          # 平台无关的统一消息模型 (IncomingMessage)
│   ├── channel.py        # 渠道抽象基类 (BaseChannel)
│   ├── agent_manager.py  # Antigravity Agent 持久化会话、自愈、并发锁与超时回收
│   └── gateway.py        # 核心路由器 (鉴权、内置命令、断线重连、Typing 心跳、分片)
├── channels/
│   ├── weixin_ilink.py   # 微信个人号 ClawBot / iLink 长轮询渠道 + 扫码登录
│   └── telegram.py       # Telegram Bot 异步渠道
├── config.py             # 环境变量与 .env 配置加载
└── main.py               # 程序入口与多渠道并行启动
```

### 扩展新平台（例如飞书、钉钉、Discord）
只需在 `bot_gateway/channels/` 下新增一个继承 `BaseChannel` 的类，实现：
1. `start(on_message)`：监听平台消息并转为 `IncomingMessage` 回调。
2. `stop()`：优雅关闭连接。
3. `send_text(chat_id, text)`：发送文本回复。
4. `send_typing(chat_id)`（可选）：发送“正在输入”状态。

然后在 `main.py` 中调用 `gateway.register_channel(...)` 注册即可，无需改动任何 Agent 逻辑。

---

## 快速开始（一键引导，支持 macOS / Linux / Windows）

- **macOS / Linux**：
  ```bash
  ./start_bot.sh
  ```
- **Windows（CMD / PowerShell）**：
  ```bat
  start_bot.bat
  ```

脚本会自动完成以下全部流程：
1. 检查 Python 3.11+ 并自动创建虚拟环境 `bot_gateway/.venv`、安装所需依赖。
2. 首次运行自动进入**交互式引导向导**：
   - 选择启用的渠道（微信 ClawBot / Telegram）并扫码登录、自动填入白名单；
   - 选择后端模式：**`agy` CLI**（推荐，直接复用本机 Google 账号 OAuth 订阅额度，**无需 `GEMINI_API_KEY`**）或 **Python SDK**（需 `GEMINI_API_KEY` / Vertex AI）；
   - 选择默认模型、工作区目录和权限模式，自动生成 `bot_gateway/.env`。
3. 引导完成后直接启动网关；后续再次运行脚本会跳过向导直接启动。

常用参数与后台管理（macOS/Linux 用 `./start_bot.sh`，Windows 用 `start_bot.bat`）：
- `start`（或 `-d` / `--daemon`）：**后台守护启动**（不占用终端）
- `stop`：停止后台网关
- `restart`：后台重启网关
- `status`：查看运行状态与 PID
- `logs`（或 `logs -f`）：查看最近日志 / 实时跟踪日志
- `setup`（或 `--setup`）：重新运行配置引导向导
- `login [平台]`（如 `login weixin`、`login telegram`）：登录或配置指定平台的凭据
- `autostart [enable|disable|status]`：开启/关闭/查看开机自启（支持 macOS LaunchAgent / Linux systemd / Windows Startup）
- `path [install|uninstall|status]`：注册/卸载全局 `antbot` 命令到 PATH（注册后可在任意目录直接运行 `antbot`）

### 内置聊天命令
- `/new`（或 `/reset`）：新建对话，清空当前上下文（保留已选模型与权限）
- `/stop`（或 `/cancel`）：立即中断当前正在执行的耗时任务
- `/model [模型名]`：查看当前模型与常用列表，或切换模型（如 `/model gemini-4-hydrogen`、`/model default`）
- `/mode [ro|rw]`：查看或切换权限模式（`ro` 只读安全 / `rw` 读写与命令执行）
- `/ws [路径]`：查看或切换当前工作区目录（如 `/ws ~/projects/my-app`）
- `/status`：查看当前会话状态（模型、工作区、权限、活跃状态、全局会话数）
- `/id`：查看当前用户的 `user_id` 和 `chat_id`
- `/help`：查看命令帮助

### Telegram 专属增强
- **命令菜单自动注册**：启动时自动注册 `/` 快捷命令提示，无需手打。
- **内联交互按钮**：发送 `/model`、`/mode`、`/status` 会弹出原生点击按钮，一点即切。
- **群聊与话题群（Topics）**：拉入群聊后支持 `@bot` 提及、回复 Bot 消息或 `/cmd@bot` 触发，并按 `message_thread_id` 隔离话题上下文。
- **HTML 富文本与多媒体**：自动将 Markdown 转为 Telegram HTML 渲染，并支持图片、文档、视频、GIF、音频与语音的双向收发。
