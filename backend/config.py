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
    if raw in {"mock", "demo"}:
        return "mock"
    if raw in {"qwen_local", "wan_local"}:
        return raw
    return "auto"


# 引擎选择：auto（默认）| ark（火山方舟）| dreamina（即梦官方 CLI）| mock（本地演示）
PROVIDER = _normalize_provider_name(os.getenv("PROVIDER", "auto"))
IMAGE_PROVIDER = _normalize_provider_name(os.getenv("IMAGE_PROVIDER", "")) if os.getenv("IMAGE_PROVIDER", "").strip() else ""
VIDEO_PROVIDER = _normalize_provider_name(os.getenv("VIDEO_PROVIDER", "")) if os.getenv("VIDEO_PROVIDER", "").strip() else ""

QWEN_LOCAL_DIR = os.getenv("QWEN_LOCAL_DIR", "").strip()
QWEN_IMAGE_SIZE = os.getenv("QWEN_IMAGE_SIZE", "768x1024").strip()
WAN_LOCAL_DIR = os.getenv("WAN_LOCAL_DIR", "").strip()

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

_FORCE_MOCK = _truthy(os.getenv("MOCK_MODE", ""))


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
    """解析图片或视频引擎。本机模型不可静默回退到在线服务。"""
    if _FORCE_MOCK:
        return "mock"

    override = IMAGE_PROVIDER if kind == "image" else VIDEO_PROVIDER
    choice = override or PROVIDER

    if choice == "wan_local":
        if kind != "video":
            raise ValueError("wan_local 只支持视频，请单独配置 VIDEO_PROVIDER")
        return choice

    if choice == "qwen_local":
        if kind != "image":
            raise ValueError("qwen_local 只支持图片，请单独配置 IMAGE_PROVIDER")
        return choice

    if choice == "mock":
        return "mock"
    if choice == "dreamina":
        return "dreamina"
    if choice == "ark":
        return "ark" if ARK_API_KEY else "mock"

    # auto 模式：优先使用已配置密钥的火山方舟，其次自动检测即梦 CLI，否则走演示模式
    if ARK_API_KEY:
        return "ark"
    if find_dreamina_bin():
        return "dreamina"
    return "mock"


PORT = int(os.getenv("PORT", "8000"))

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
