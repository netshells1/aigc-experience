#!/bin/zsh
# 启动本机 ComfyUI（Qwen-Image-2.1 GGUF 图生图）
# 用法：Finder 双击，或终端执行 ./start_comfyui_qwen.command

set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
# 兼容：仓库内 tools/ComfyUI，或工作区 ../tools/ComfyUI
COMFY="$ROOT/ComfyUI"
if [[ ! -d "$COMFY" ]]; then
  COMFY="$(cd "$ROOT/../.." && pwd)/tools/ComfyUI"
fi
MODELS="$ROOT/../models/qwen-image-2.1"
PORT="${COMFYUI_PORT:-8188}"

RED=$'\033[31m'
GREEN=$'\033[32m'
CYAN=$'\033[36m'
BOLD=$'\033[1m'
RESET=$'\033[0m'

echo "${BOLD}${CYAN}ComfyUI · Qwen-Image-2.1${RESET}"
echo

if [[ ! -d "$COMFY" ]]; then
  echo "${RED}[错误] 未找到 ComfyUI：$COMFY${RESET}"
  read -r '?按回车键退出…'
  exit 1
fi

link_one() {
  local src="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [[ -e "$dest" || -L "$dest" ]]; then
    rm -f "$dest"
  fi
  ln -sf "$src" "$dest"
  echo "  链接 $(basename "$dest")"
}

echo "同步权重到 ComfyUI models/ …"
UNET_NAME="${QWEN_UNET_NAME:-}"
UNET=""
if [[ -n "$UNET_NAME" ]]; then
  UNET="$(find "$MODELS/unet" -name "$UNET_NAME" -type f 2>/dev/null | head -1)"
fi
if [[ -z "$UNET" ]]; then
  for cand in qwen-image-2.1-Q5_K_M.gguf qwen-image-2.1-Q4_K_M.gguf; do
    UNET="$(find "$MODELS/unet" -name "$cand" -type f 2>/dev/null | head -1)"
    if [[ -n "$UNET" ]]; then
      UNET_NAME="$cand"
      break
    fi
  done
fi
TE="$(find "$MODELS/text_encoders" -name 'qwen3vl_8b_int8_convrot.safetensors' -type f 2>/dev/null | head -1)"
VAE="$(find "$MODELS/vae" -name 'qwen_image_2.1_vae_bf16.safetensors' -type f 2>/dev/null | head -1)"

missing=0
if [[ -z "$UNET" ]]; then
  echo "${RED}缺少 unet: qwen-image-2.1-Q5_K_M.gguf（或 Q4_K_M 兜底）${RESET}"
  missing=1
fi
if [[ -z "$TE" ]]; then
  echo "${RED}缺少 text encoder: qwen3vl_8b_int8_convrot.safetensors${RESET}"
  missing=1
fi
if [[ -z "$VAE" ]]; then
  echo "${RED}缺少 vae: qwen_image_2.1_vae_bf16.safetensors${RESET}"
  missing=1
fi
if [[ "$missing" -ne 0 ]]; then
  echo "请先完成 models/qwen-image-2.1 下载后再启动。"
  read -r '?按回车键退出…'
  exit 1
fi

echo "  使用 unet: ${UNET_NAME}"
mkdir -p "$COMFY/models/unet" "$COMFY/models/diffusion_models" "$COMFY/models/text_encoders" "$COMFY/models/vae"
link_one "$UNET" "$COMFY/models/unet/$UNET_NAME"
link_one "$UNET" "$COMFY/models/diffusion_models/$UNET_NAME"
link_one "$TE" "$COMFY/models/text_encoders/qwen3vl_8b_int8_convrot.safetensors"
link_one "$VAE" "$COMFY/models/vae/qwen_image_2.1_vae_bf16.safetensors"

if [[ ! -d "$COMFY/custom_nodes/ComfyUI-GGUF" ]]; then
  echo "${RED}缺少 custom_nodes/ComfyUI-GGUF（leejet）${RESET}"
  read -r '?按回车键退出…'
  exit 1
fi

cd "$COMFY"
if [[ ! -d .venv ]]; then
  echo "创建 ComfyUI 虚拟环境…"
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --upgrade pip
python -c "import torch" 2>/dev/null || python -m pip install -q torch torchvision torchaudio
python -m pip install -q -r requirements.txt

echo
echo "========================================"
echo "  ${GREEN}ComfyUI 启动中${RESET}"
echo "  API: http://127.0.0.1:${PORT}"
echo "  体验站请设 IMAGE_PROVIDER=qwen"
echo "  按 Ctrl+C 停止"
echo "========================================"
echo

# M4 16GB：低显存 + 禁用智能常驻，给编码器/扩散轮换留空间
exec python main.py \
  --listen 127.0.0.1 \
  --port "$PORT" \
  --lowvram \
  --disable-smart-memory \
  --preview-method none
