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

echo
echo "========================================"
echo "  ${GREEN}AIGC Experience 已启动${RESET}"
echo "  竖屏体验： ${PORTRAIT_URL}"
echo "  横屏页：   ${URL}"
echo "  取件站：   ${PICKUP_URL}/portrait"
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
