#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

VENV_DIR="bot_gateway/.venv"
REQ_FILE="bot_gateway/requirements.txt"
MARKER_FILE="$VENV_DIR/.deps_installed"
DATA_DIR="bot_gateway/data"
ENV_FILE="bot_gateway/.env"
PID_FILE="$DATA_DIR/gateway.pid"
LOCK_FILE="$DATA_DIR/gateway.lock"
LOG_FILE="$DATA_DIR/gateway.log"

ensure_env() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "未找到 python3，请先安装 Python 3.11+。"
    exit 1
  fi

  python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || {
    echo "当前 Python 版本过低，请使用 Python 3.11 或更高版本。"
    exit 1
  }

  if [ ! -d "$VENV_DIR" ]; then
    echo "首次运行，正在创建虚拟环境 ($VENV_DIR)..."
    python3 -m venv "$VENV_DIR"
  fi

  if [ ! -f "$MARKER_FILE" ] || [ "$REQ_FILE" -nt "$MARKER_FILE" ]; then
    echo "正在安装/更新依赖..."
    "$VENV_DIR/bin/pip" install --upgrade pip -q
    "$VENV_DIR/bin/pip" install -r "$REQ_FILE"
    touch "$MARKER_FILE"
  fi
}

get_running_pid() {
  local pid=""
  if [ -f "$PID_FILE" ]; then
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      echo "$pid"
      return 0
    fi
  fi
  if [ -f "$LOCK_FILE" ]; then
    pid="$(cat "$LOCK_FILE" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      echo "$pid"
      return 0
    fi
  fi
  return 1
}

stop_daemon() {
  local pid=""
  if ! pid="$(get_running_pid)"; then
    rm -f "$PID_FILE"
    echo "网关当前未在运行。"
    return 0
  fi

  echo "正在停止网关进程 (PID=$pid)..."
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 40); do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PID_FILE"
      echo "网关已停止。"
      return 0
    fi
    sleep 0.25
  done

  echo "进程未响应 SIGTERM，强制终止 (PID=$pid)..."
  kill -9 "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
}

start_daemon() {
  ensure_env
  if [ ! -f "$ENV_FILE" ]; then
    echo "未检测到配置文件 $ENV_FILE，请先在前台运行一次完成引导配置："
    echo "  ./start_bot.sh --setup"
    exit 1
  fi

  local existing_pid=""
  if existing_pid="$(get_running_pid)"; then
    echo "网关已在后台运行中 (PID=$existing_pid)。"
    echo "查看日志: ./start_bot.sh logs"
    return 0
  fi

  mkdir -p "$DATA_DIR"
  nohup "$VENV_DIR/bin/python" -m bot_gateway.main >> "$LOG_FILE" 2>&1 < /dev/null &
  local new_pid=$!
  echo "$new_pid" > "$PID_FILE"

  sleep 1
  if kill -0 "$new_pid" 2>/dev/null; then
    echo "网关已在后台启动 (PID=$new_pid)。"
    echo "  查看状态: ./start_bot.sh status"
    echo "  实时日志: ./start_bot.sh logs -f"
    echo "  停止服务: ./start_bot.sh stop"
  else
    rm -f "$PID_FILE"
    echo "后台启动失败，最近日志如下："
    tail -n 30 "$LOG_FILE" 2>/dev/null || true
    exit 1
  fi
}

show_status() {
  local pid=""
  if pid="$(get_running_pid)"; then
    echo "网关运行中 (PID=$pid)"
    echo "日志文件: $LOG_FILE"
  else
    echo "网关未运行。"
  fi
}

show_logs() {
  if [ ! -f "$LOG_FILE" ]; then
    echo "暂无日志文件 ($LOG_FILE)。"
    return 0
  fi
  if [ "${1:-}" = "-f" ]; then
    tail -n 50 -f "$LOG_FILE"
  else
    tail -n 80 "$LOG_FILE"
  fi
}

CMD="${1:-}"
case "$CMD" in
  start|-d|--daemon)
    start_daemon
    ;;
  stop)
    stop_daemon
    ;;
  restart)
    stop_daemon
    start_daemon
    ;;
  status)
    show_status
    ;;
  logs)
    shift
    show_logs "${1:-}"
    ;;
  --restart)
    shift
    stop_daemon
    ensure_env
    exec "$VENV_DIR/bin/python" -m bot_gateway.main "$@"
    ;;
  *)
    ensure_env
    exec "$VENV_DIR/bin/python" -m bot_gateway.main "$@"
    ;;
esac
