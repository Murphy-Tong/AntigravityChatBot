# AntigravityChatBot (`Antigravity Multi-Platform Bot Gateway`)

基于 **Antigravity (`agy` CLI / Python SDK)** 构建的高可用多平台聊天机器人网关，支持通过 **微信（个人号 ClawBot / iLink）** 与 **Telegram** 远程驱动本地 Antigravity Agent。

---

## 核心特性

- **双后端免 Key / Key 灵活切换**
  - **`agy` CLI 模式（默认推荐）**：直接复用本机已登录的 Google 账号 OAuth 订阅额度，**无需配置 `GEMINI_API_KEY`**。
  - **Python SDK 模式**：支持 `GEMINI_API_KEY` 与 Vertex AI，提供原生多模态与工具调用流。
- **双平台 + Vue 3 WebUI**
  - **Vue 3 WebUI（内置 `http://127.0.0.1:7878`）**：支持网页 SSE 实时流式对话、工具进度展示、跨平台会话管理、Soul 人设可视化切换与实时日志查看。
  - **微信（iLink / ClawBot）**：长轮询免公网 IP 接入、终端扫码登录、图片/文件收发、排版美化、输入中提示、阶段性工具执行进度播报。
  - **Telegram**：自动注册 `/` 命令菜单、原生 **Inline Keyboard 交互按钮**、打字机式**实时流式消息编辑**、HTML 富文本渲染、群聊 `@bot`/回复触发、话题群（Topics）隔离以及全媒体收发。
- **高可用与跨平台**
  - 跨重启持久化会话轨迹（`save_dir`）、隔离应用数据目录（`app_data_dir`）、断线指数退避重连、发送重试、单实例防重锁、滚动日志与超时自愈。
  - 原生支持 **macOS / Linux / Windows**，提供一键引导与后台守护管理。

---

## 快速开始

- **macOS / Linux**：
  ```bash
  ./start_bot.sh
  ```
- **Windows（CMD / PowerShell）**：
  ```bat
  start_bot.bat
  ```

首次运行会自动创建虚拟环境、安装依赖并进入**交互式引导向导**（选择通道、微信扫码自动填白名单、选择 `agy` CLI 或 SDK、设置默认模型与工作区）。

若 `webui/dist` 尚未生成，`npm install && npm run build` 会在**后台异步执行**（日志见 `webui/build.log`），网关启动不被阻塞；构建期间打开 WebUI 会看到“正在后台构建”提示页，构建完成后自动刷新即可，无需重启服务。

### 命令行工具（macOS/Linux 用 `./start_bot.sh`，Windows 用 `start_bot.bat`，或 `pip install -e .` / `path install` 后直接用 `agybot`）

```bash
./start_bot.sh start           # 后台守护启动（-d / --daemon）
./start_bot.sh status          # 查看运行状态与 PID
./start_bot.sh logs -f         # 实时跟踪日志（-n 指定行数）
./start_bot.sh restart         # 后台重启
./start_bot.sh stop            # 停止后台服务
./start_bot.sh doctor          # 环境、依赖、凭据与配置体检
./start_bot.sh config          # 查看生效配置（敏感信息自动脱敏）
./start_bot.sh sessions        # 查看持久化会话（--clear 可清空）
./start_bot.sh setup           # 运行交互式配置向导
./start_bot.sh login [平台]    # 登录/配置平台凭据（weixin / telegram）
./start_bot.sh autostart enable  # 开启开机自启（disable 关闭 / status 查看）
./start_bot.sh path install      # 注册全局 `agybot` 命令到 PATH（uninstall 卸载 / status 查看）
./start_bot.sh test              # 运行全部单元测试
./start_bot.sh --version       # 查看版本
```

---

## 常用聊天命令

| 命令 | 说明 |
| :--- | :--- |
| `/new`（或 `/reset`） | 新建对话并清空当前上下文（保留已选模型与工作区） |
| `/stop`（或 `/cancel`） | 立即中断当前正在执行的耗时任务 |
| `/model [模型名]` | 查看/切换模型（Telegram 下会弹出可点击按钮） |
| `/mode [ro\|rw]` | 查看/切换权限模式（只读安全 / 读写与命令执行） |
| `/ws [路径]` | 查看或切换工作区目录（目录不存在时自动创建） |
| `/status` | 查看当前会话状态、持久化 ID、模型与工作区 |
| `/id` | 查看当前 `user_id` 与 `chat_id` |
| `/help` | 查看命令帮助 |

---

## 运行单元测试

```bash
bot_gateway/.venv/bin/python -m unittest discover -s tests -v
```

更多技术细节与目录结构见 [bot_gateway/README.md](bot_gateway/README.md)。
