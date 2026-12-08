#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

VENV_DIR="bot_gateway/.venv"
REQ_FILE="bot_gateway/requirements.txt"
MARKER_FILE="$VENV_DIR/.deps_installed"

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

if [ "${1:-}" = "--restart" ]; then
  shift
  LOCK_FILE="bot_gateway/data/gateway.lock"
  if [ -f "$LOCK_FILE" ]; then
    OLD_PID="$(cat "$LOCK_FILE" 2>/dev/null || true)"
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
      echo "正在停止旧网关进程 (PID=$OLD_PID)..."
      kill "$OLD_PID" 2>/dev/null || true
      for _ in $(seq 1 20); do
        if ! kill -0 "$OLD_PID" 2>/dev/null; then
          break
        fi
        sleep 0.25
      done
    fi
  fi
fi

exec "$VENV_DIR/bin/python" -m bot_gateway.main "$@"
