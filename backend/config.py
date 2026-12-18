"""AIGC Experience 配置 / Configuration."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent

if load_dotenv:
    load_dotenv(BASE_DIR / ".env")


def _path_from_env(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    return Path(raw).expanduser().resolve() if raw else default.resolve()


STYLES_FILE = BASE_DIR / "styles.yaml"
VIDEO_TEMPLATES_FILE = BASE_DIR / "video_templates.yaml"
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = _path_from_env("DATA_DIR", BASE_DIR / "data")
OUTPUT_DIR = _path_from_env("OUTPUT_DIR", BASE_DIR / "output")
DB_PATH = _path_from_env("DB_PATH", DATA_DIR / "aigc_experience.db")

# 独立取件站地址（体验页「凭编号取件」跳转）
PICKUP_URL = os.getenv("PICKUP_URL", "http://localhost:8001").rstrip("/")


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


def _normalize_provider_name(name: str) -> str:
    raw = (name or "").strip().lower()
    if raw in {"ark", "volc", "volcengine"}:
        return "ark"
    if raw in {"dreamina", "dreamina-canvas", "jimeng", "dreamina-cli", "jimeng-cli", "cli"}:
        return "dreamina"
    if raw in {"qwen", "qwen_comfy", "qwen-comfy", "comfy", "comfyui", "qwen-image", "qwen_image"}:
        return "qwen"
    if raw in {"wan", "wan22", "wan-2.2", "wan22_i2v", "wan-comfy"}:
        return "wan"
    if raw in {"mock", "demo"}:
        return "mock"
    return "auto"


# 引擎选择：auto（默认）| ark（火山方舟）| dreamina（即梦官方 CLI）| qwen（本机 ComfyUI）| mock（本地演示）
PROVIDER = _normalize_provider_name(os.getenv("PROVIDER", "auto"))
IMAGE_PROVIDER = _normalize_provider_name(os.getenv("IMAGE_PROVIDER", "")) if os.getenv("IMAGE_PROVIDER", "").strip() else ""
VIDEO_PROVIDER = _normalize_provider_name(os.getenv("VIDEO_PROVIDER", "")) if os.getenv("VIDEO_PROVIDER", "").strip() else ""

# 火山方舟 Ark（图生图 Seedream + 图生视频 Seedance）
ARK_API_KEY = os.getenv("ARK_API_KEY", "").strip()
ARK_BASE_URL = os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3").strip()
ARK_MODEL = os.getenv("ARK_MODEL", "doubao-seedream-5-0-flash-260915").strip()
ARK_SIZE = os.getenv("ARK_SIZE", "2K").strip()
ARK_WATERMARK = _truthy(os.getenv("ARK_WATERMARK", "true"))

ARK_VIDEO_MODEL = os.getenv("ARK_VIDEO_MODEL", "doubao-seedance-1-5-pro-251215").strip()
ARK_VIDEO_RESOLUTION = os.getenv("ARK_VIDEO_RESOLUTION", "720p").strip()
ARK_VIDEO_DURATION = int(os.getenv("ARK_VIDEO_DURATION", "5") or "5")
ARK_VIDEO_RATIO = os.getenv("ARK_VIDEO_RATIO", "adaptive").strip()

# 即梦官方 CLI（dreamina-canvas，消耗即梦账号个人积分）
DREAMINA_BIN = os.getenv("DREAMINA_BIN", "").strip()
DREAMINA_PROJECT_ID = os.getenv("DREAMINA_PROJECT_ID", "").strip()
DREAMINA_IMAGE_MODEL = os.getenv("DREAMINA_IMAGE_MODEL", "high_aes_general_v50_flash").strip()
DREAMINA_IMAGE_RESOLUTION = os.getenv("DREAMINA_IMAGE_RESOLUTION", "1.5K").strip()
DREAMINA_IMAGE_CREDIT_CEILING = int(os.getenv("DREAMINA_IMAGE_CREDIT_CEILING", "6") or "6")
DREAMINA_VIDEO_MODEL = os.getenv("DREAMINA_VIDEO_MODEL", "seedance_2.0_fast_vip").strip()
DREAMINA_VIDEO_RESOLUTION = os.getenv("DREAMINA_VIDEO_RESOLUTION", "480p").strip()
DREAMINA_VIDEO_DURATION = int(os.getenv("DREAMINA_VIDEO_DURATION", "15") or "15")
DREAMINA_VIDEO_CREDIT_CEILING = int(os.getenv("DREAMINA_VIDEO_CREDIT_CEILING", "70") or "70")

# 本机 ComfyUI · Qwen-Image-2.1 GGUF（图生图）
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").strip().rstrip("/")
QWEN_STEPS = int(os.getenv("QWEN_STEPS", "18") or "18")
QWEN_CFG = float(os.getenv("QWEN_CFG", "1.0") or "1.0")
QWEN_RESOLUTION = int(os.getenv("QWEN_RESOLUTION", "768") or "768")
QWEN_SAMPLER = os.getenv("QWEN_SAMPLER", "euler").strip() or "euler"
QWEN_SCHEDULER = os.getenv("QWEN_SCHEDULER", "simple").strip() or "simple"
QWEN_TIMEOUT_SEC = int(os.getenv("QWEN_TIMEOUT_SEC", "1800") or "1800")
# 默认 Q6_K；可改 Q5_K_M / Q4_K_M 等（需已下载到 models/qwen-image-2.1/unet/）
QWEN_UNET_NAME = os.getenv("QWEN_UNET_NAME", "qwen-image-2.1-Q6_K.gguf").strip() or "qwen-image-2.1-Q6_K.gguf"
# CLIP 文本编码器设备：default（优先 GPU）| cpu
QWEN_CLIP_DEVICE = os.getenv("QWEN_CLIP_DEVICE", "default").strip() or "default"
# Cache 节点设备：auto | gpu | cpu | off
QWEN_CACHE_DEVICE = os.getenv("QWEN_CACHE_DEVICE", "gpu").strip() or "gpu"

# ---------------- 本机 ComfyUI · Wan 2.2 TI2V-5B（图生视频） ----------------
WAN_STEPS = int(os.getenv("WAN_STEPS", "10") or "10")
WAN_CFG = float(os.getenv("WAN_CFG", "5.0") or "5.0")
WAN_SAMPLER = os.getenv("WAN_SAMPLER", "uni_pc").strip() or "uni_pc"
WAN_SCHEDULER = os.getenv("WAN_SCHEDULER", "simple").strip() or "simple"
WAN_SHIFT = float(os.getenv("WAN_SHIFT", "8.0") or "8.0")
WAN_FPS = int(os.getenv("WAN_FPS", "24") or "24")
WAN_WIDTH = int(os.getenv("WAN_WIDTH", "704") or "704")
WAN_HEIGHT = int(os.getenv("WAN_HEIGHT", "1280") or "1280")
# 帧数 = 4*n+1；121 帧 ≈ 5 秒 @24fps
WAN_LENGTH = int(os.getenv("WAN_LENGTH", "121") or "121")
WAN_TIMEOUT_SEC = int(os.getenv("WAN_TIMEOUT_SEC", "1800") or "1800")
WAN_UNET_NAME = os.getenv("WAN_UNET_NAME", "wan2.2_ti2v_5B_fp16.safetensors").strip() or "wan2.2_ti2v_5B_fp16.safetensors"
WAN_CLIP_NAME = os.getenv("WAN_CLIP_NAME", "umt5_xxl_fp8_e4m3fn_scaled.safetensors").strip() or "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
WAN_VAE_NAME = os.getenv("WAN_VAE_NAME", "wan2.2_vae.safetensors").strip() or "wan2.2_vae.safetensors"

_FORCE_MOCK = _truthy(os.getenv("MOCK_MODE", ""))


def _comfyui_available() -> bool:
    """本机 ComfyUI 是否有响应（用于 auto 选择图生视频引擎）。"""
    import socket
    from urllib.parse import urlparse

    parsed = urlparse(COMFYUI_URL or "http://127.0.0.1:8188")
    try:
        with socket.create_connection((parsed.hostname or "127.0.0.1", parsed.port or 8188), timeout=0.5):
            return True
    except OSError:
        return False


def find_dreamina_bin() -> Optional[str]:
    """查找本机安装的即梦官方 dreamina-canvas CLI 可执行文件。"""
    if DREAMINA_BIN:
        found = shutil.which(DREAMINA_BIN)
        if found:
            return found
        if Path(DREAMINA_BIN).is_file():
            return str(Path(DREAMINA_BIN))

    for bin_name in ("dreamina-canvas", "dreamina"):
        found = shutil.which(bin_name)
        if found:
            return found

    home = Path.home()
    local_app = Path(os.getenv("LOCALAPPDATA", "")) if os.getenv("LOCALAPPDATA") else None
    candidates = [
        home / "bin" / "dreamina-canvas.exe",
        home / "bin" / "dreamina-canvas",
        home / ".local" / "bin" / "dreamina-canvas.exe",
        home / ".local" / "bin" / "dreamina-canvas",
        home / "bin" / "dreamina.exe",
        home / ".local" / "bin" / "dreamina.exe",
        home / ".local" / "bin" / "dreamina",
    ]
    if local_app:
        candidates.extend(
            [
                local_app / "dreamina" / "bin" / "dreamina-canvas.exe",
                local_app / "Programs" / "dreamina" / "dreamina-canvas.exe",
            ]
        )
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def resolve_provider(kind: str = "image") -> str:
    """解析图片或视频所使用的 Provider：'ark' | 'dreamina' | 'qwen' | 'mock'。"""
    if _FORCE_MOCK:
        return "mock"

    override = IMAGE_PROVIDER if kind == "image" else VIDEO_PROVIDER
    choice = override or PROVIDER

    if choice == "mock":
        return "mock"
    if choice == "dreamina":
        return "dreamina"
    if choice == "wan":
        # Wan 仅支持图生视频
        return "wan" if kind == "video" else "mock"
    if choice == "qwen":
        # qwen 仅支持图生图；视频侧若被误配则回退
        return "qwen" if kind == "image" else "mock"
    if choice == "ark":
        return "ark" if ARK_API_KEY else "mock"

    # auto 模式：优先使用已配置密钥的火山方舟，其次自动检测即梦 CLI / 本机 ComfyUI，否则走演示模式
    if ARK_API_KEY:
        return "ark"
    if find_dreamina_bin():
        return "dreamina"
    if kind == "video" and _comfyui_available():
        return "wan"
    return "mock"


PORT = int(os.getenv("PORT", "8000"))

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
