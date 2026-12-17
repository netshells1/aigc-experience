#!/bin/zsh
# AIGC Experience 一键启动（macOS）
# 用法：Finder 双击，或终端执行 ./start.command

set -euo pipefail
cd "$(dirname "$0")"

RED=$'\033[31m'
GREEN=$'\033[32m'
CYAN=$'\033[36m'
BOLD=$'\033[1m'
RESET=$'\033[0m'

echo "${BOLD}${CYAN}AIGC Experience · 体验站启动器${RESET}"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "${RED}[错误] 未找到 python3。请先安装 Python 3.10+${RESET}"
  echo "推荐：brew install python@3.12"
  echo
  read -r '?按回车键退出…'
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_OK="$(python3 -c 'import sys; print(int(sys.version_info >= (3, 10)))')"
if [[ "$PY_OK" != "1" ]]; then
  echo "${RED}[错误] 需要 Python 3.10+，当前为 ${PY_VER}${RESET}"
  read -r '?按回车键退出…'
  exit 1
fi

if [[ ! -f .env ]]; then
  if [[ -f .env.example ]]; then
    cp .env.example .env
    echo "已从 .env.example 生成 .env（未配置 Key 也可先用演示模式）"
  else
    echo "${RED}[错误] 缺少 .env / .env.example${RESET}"
    read -r '?按回车键退出…'
    exit 1
  fi
fi

if [[ ! -d .venv ]]; then
  echo "正在创建虚拟环境…"
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "正在检查 / 安装依赖…"
python -m pip install -q -r requirements.txt

read_env() {
  local key="$1" default="$2"
  python - "$key" "$default" <<'PY'
import sys
from pathlib import Path
key, default = sys.argv[1], sys.argv[2]
env = Path(".env")
if env.exists():
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            print(v.strip().strip('"').strip("'") or default)
            break
    else:
        print(default)
else:
    print(default)
PY
}

PORT="$(read_env PORT 8000)"
PICKUP_URL="$(read_env PICKUP_URL http://localhost:8001)"
PICKUP_URL="${PICKUP_URL%/}"
URL="http://localhost:${PORT}"
PORTRAIT_URL="${URL}/portrait"

IMAGE_PROVIDER="$(read_env IMAGE_PROVIDER "")"
PROVIDER="$(read_env PROVIDER auto)"
COMFYUI_URL="$(read_env COMFYUI_URL http://127.0.0.1:8188)"
COMFYUI_URL="${COMFYUI_URL%/}"

needs_qwen=0
case "${IMAGE_PROVIDER:l}" in
  qwen|qwen_comfy|qwen-comfy|comfy|comfyui|qwen-image|qwen_image) needs_qwen=1 ;;
esac
if [[ "$needs_qwen" -eq 0 ]]; then
  case "${PROVIDER:l}" in
    qwen|qwen_comfy|qwen-comfy|comfy|comfyui|qwen-image|qwen_image) needs_qwen=1 ;;
  esac
fi

COMFY_PID=""
COMFY_STARTED_BY_US=0
COMFY_LOG="$(pwd)/.comfyui_qwen.log"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
COMFY_SERVE="$SCRIPT_DIR/tools/comfyui_qwen_serve.sh"
if [[ ! -x "$COMFY_SERVE" ]]; then
  COMFY_SERVE="$(cd "$SCRIPT_DIR/.." && pwd)/tools/comfyui_qwen_serve.sh"
fi

cleanup() {
  if [[ "$COMFY_STARTED_BY_US" -eq 1 && -n "$COMFY_PID" ]]; then
    echo
    echo "正在停止本机 Qwen / ComfyUI (pid=$COMFY_PID)…"
    kill "$COMFY_PID" 2>/dev/null || true
    wait "$COMFY_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [[ "$needs_qwen" -eq 1 ]]; then
  COMFY_PORT="$(python - "$COMFYUI_URL" <<'PY'
import sys
from urllib.parse import urlparse
u = urlparse(sys.argv[1])
print(u.port or 8188)
PY
)"
  if curl -fsS "${COMFYUI_URL}/system_stats" >/dev/null 2>&1; then
    echo "${GREEN}检测到 ComfyUI 已在运行${RESET}：${COMFYUI_URL}"
  else
    if [[ ! -x "$COMFY_SERVE" ]]; then
      chmod +x "$COMFY_SERVE" 2>/dev/null || true
    fi
    if [[ ! -f "$COMFY_SERVE" ]]; then
      echo "${RED}[错误] 找不到 $COMFY_SERVE${RESET}"
      read -r '?按回车键退出…'
      exit 1
    fi
    echo "正在后台启动本机 Qwen / ComfyUI（端口 ${COMFY_PORT}）…"
    echo "日志：$COMFY_LOG"
    "$COMFY_SERVE" "$COMFY_PORT" >"$COMFY_LOG" 2>&1 &
    COMFY_PID=$!
    COMFY_STARTED_BY_US=1
    ready=0
    for _ in {1..90}; do
      if curl -fsS "${COMFYUI_URL}/system_stats" >/dev/null 2>&1; then
        ready=1
        break
      fi
      if ! kill -0 "$COMFY_PID" 2>/dev/null; then
        echo "${RED}[错误] ComfyUI 启动失败，见日志：$COMFY_LOG${RESET}"
        tail -n 40 "$COMFY_LOG" 2>/dev/null || true
        read -r '?按回车键退出…'
        exit 1
      fi
      sleep 0.5
    done
    if [[ "$ready" -ne 1 ]]; then
      echo "${RED}[错误] 等待 ComfyUI 就绪超时：$COMFYUI_URL${RESET}"
      echo "日志：$COMFY_LOG"
      read -r '?按回车键退出…'
      exit 1
    fi
    echo "${GREEN}ComfyUI 已就绪${RESET}：${COMFYUI_URL}"
  fi
fi

echo
echo "========================================"
echo "  ${GREEN}AIGC Experience 已启动${RESET}"
echo "  竖屏体验： ${PORTRAIT_URL}"
echo "  横屏页：   ${URL}"
echo "  取件站：   ${PICKUP_URL}/portrait"
if [[ "$needs_qwen" -eq 1 ]]; then
  echo "  本机模型： ${COMFYUI_URL}"
fi
echo "  按 Ctrl+C 可停止服务"
echo "========================================"
echo

(
  for _ in {1..40}; do
    if curl -fsS "${URL}/api/health" >/dev/null 2>&1; then
      open "$PORTRAIT_URL"
      exit 0
    fi
    sleep 0.35
  done
) &

python run.py
echo
read -r '?服务已结束，按回车键关闭窗口…'
