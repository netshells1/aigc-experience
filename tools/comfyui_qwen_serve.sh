#!/bin/zsh
# 非交互启动 ComfyUI（供体验站 start.command 后台调用）
# 用法：./comfyui_qwen_serve.sh [port]

set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
# 兼容：仓库内 tools/ComfyUI，或工作区 ../tools/ComfyUI
COMFY="$ROOT/ComfyUI"
if [[ ! -d "$COMFY" ]]; then
  COMFY="$(cd "$ROOT/../.." && pwd)/tools/ComfyUI"
fi
MODELS="$ROOT/../models/qwen-image-2.1"
PORT="${1:-${COMFYUI_PORT:-8188}}"
# 优先更高量化；可用环境变量覆盖，例如 QWEN_UNET_NAME=qwen-image-2.1-Q6_K.gguf
UNET_NAME="${QWEN_UNET_NAME:-}"

if [[ ! -d "$COMFY" ]]; then
  echo "[comfyui] 未找到 $COMFY" >&2
  exit 1
fi

pick_unet() {
  local name="$1"
  find "$MODELS/unet" -name "$name" -type f 2>/dev/null | head -1
}

UNET=""
if [[ -n "$UNET_NAME" ]]; then
  UNET="$(pick_unet "$UNET_NAME")"
fi
if [[ -z "$UNET" ]]; then
  for cand in qwen-image-2.1-Q5_K_M.gguf qwen-image-2.1-Q4_K_M.gguf; do
    UNET="$(pick_unet "$cand")"
    if [[ -n "$UNET" ]]; then
      UNET_NAME="$cand"
      break
    fi
  done
fi

TE="$(find "$MODELS/text_encoders" -name 'qwen3vl_8b_int8_convrot.safetensors' -type f 2>/dev/null | head -1)"
VAE="$(find "$MODELS/vae" -name 'qwen_image_2.1_vae_bf16.safetensors' -type f 2>/dev/null | head -1)"
if [[ -z "$UNET" || -z "$TE" || -z "$VAE" ]]; then
  echo "[comfyui] 权重不完整，请检查 models/qwen-image-2.1/（需要 Q5_K_M 或 Q4_K_M）" >&2
  exit 1
fi
if [[ ! -d "$COMFY/custom_nodes/ComfyUI-GGUF" ]]; then
  echo "[comfyui] 缺少 custom_nodes/ComfyUI-GGUF" >&2
  exit 1
fi

echo "[comfyui] using unet: $UNET_NAME"

mkdir -p "$COMFY/models/unet" "$COMFY/models/diffusion_models" "$COMFY/models/text_encoders" "$COMFY/models/vae"
ln -sf "$UNET" "$COMFY/models/unet/$UNET_NAME"
ln -sf "$UNET" "$COMFY/models/diffusion_models/$UNET_NAME"
ln -sf "$TE" "$COMFY/models/text_encoders/qwen3vl_8b_int8_convrot.safetensors"
ln -sf "$VAE" "$COMFY/models/vae/qwen_image_2.1_vae_bf16.safetensors"

cd "$COMFY"
if [[ ! -x .venv/bin/python ]]; then
  echo "[comfyui] 缺少 .venv，请先运行一次 start_comfyui_qwen.command 完成安装" >&2
  exit 1
fi

exec .venv/bin/python main.py \
  --listen 127.0.0.1 \
  --port "$PORT" \
  --lowvram \
  --disable-smart-memory \
  --preview-method none
