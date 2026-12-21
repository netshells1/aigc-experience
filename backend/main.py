"""AIGC Experience —— 照片 + 提示词 → 百种风格 & 动态视频

FastAPI 服务：
  GET  /api/health
  GET  /api/styles           图片风格列表（含本机写真）
  GET  /api/video-templates  视频模板列表（101–112）
  POST /api/transform        图生图并登记 取件码
  POST /api/transform-video  图生视频并登记 取件码
  GET  /api/photos/{code}    按编号查询图片或视频（兼容；正式取件走独立站）
  GET  /                     主页面
  GET  /pickup               跳转到独立取件站
"""
import asyncio
import json
import logging
import uuid

import yaml
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, db
from .album import router as album_router
from .qwen_local import LocalQwenProvider
from .wan_local import LocalWanProvider
from .providers import (
    ArkSeedanceVideoProvider,
    ArkSeedreamProvider,
    DreaminaCliProvider,
    MockProvider,
    MockVideoProvider,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger("aigc_experience")

app = FastAPI(title="AIGC Experience", version="1.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(album_router)

db.init_db()

# ---------------- 加载图片风格库 ----------------
with open(config.STYLES_FILE, encoding="utf-8") as f:
    LIBRARY = yaml.safe_load(f)
STYLES = sorted(LIBRARY["styles"], key=lambda item: not item.get("pinned", False))
STYLE_MAP = {s["id"]: s for s in STYLES}
QWEN_PROMPTS_FILE = config.FRONTEND_DIR / "assets" / "qwen-prompts.json"


def _qwen_prompts() -> dict:
    # The local kiosk and /api/styles can pick up revised presets without a GPU restart.
    with QWEN_PROMPTS_FILE.open(encoding="utf-8-sig") as f:
        return json.load(f)


for style_id, instruction in _qwen_prompts().items():
    if style_id in STYLE_MAP:
        STYLE_MAP[style_id]["qwen_prompt"] = instruction

STYLE_CODES = {s["id"]: f"{i:03d}" for i, s in enumerate(STYLES, start=1)}
# Display order must not renumber existing pickup codes.
STYLES.sort(key=lambda item: not item.get("qwen_reference", False))
DEFAULT_NEGATIVE = LIBRARY.get("common_negative", "")

CATEGORIES = {
    "portrait": {"zh": "精品写真", "en": "Portraits"},
    "anime": {"zh": "动漫", "en": "Anime"},
    "film3d": {"zh": "影视/3D", "en": "Film & 3D"},
    "art": {"zh": "艺术", "en": "Art"},
    "scifi": {"zh": "科幻", "en": "Sci-fi"},
    "guofeng": {"zh": "古风", "en": "Chinese"},
    "fun": {"zh": "趣味", "en": "Fun"},
}

# ---------------- 加载图生视频模板库 ----------------
with open(config.VIDEO_TEMPLATES_FILE, encoding="utf-8") as f:
    VIDEO_LIBRARY = yaml.safe_load(f) or {}
VIDEO_TEMPLATES = VIDEO_LIBRARY.get("templates", [])
VIDEO_TEMPLATE_MAP = {t["id"]: t for t in VIDEO_TEMPLATES}
# 视频模板三位编号从 101 起，与图片风格 001–099 互不冲突
VIDEO_TEMPLATE_CODES = {t["id"]: f"{100 + i:03d}" for i, t in enumerate(VIDEO_TEMPLATES, start=1)}
VIDEO_TEMPLATES = sorted(VIDEO_TEMPLATES, key=lambda item: not item.get("pinned", False))

VIDEO_CATEGORIES = {
    "cinema": {"zh": "电影运镜", "en": "Cinematic"},
    "magic": {"zh": "奇幻变身", "en": "Fantasy"},
    "interact": {"zh": "趣味互动", "en": "Action"},
    "vibe": {"zh": "氛围特效", "en": "Vibe & FX"},
}

# ---------------- Provider 选择 ----------------
IMAGE_MODE = config.resolve_provider("image")
VIDEO_MODE = config.resolve_provider("video")
MODE = IMAGE_MODE  # 向下兼容旧字段

if IMAGE_MODE == "qwen_local":
    provider = LocalQwenProvider(config.QWEN_LOCAL_DIR, config.QWEN_IMAGE_SIZE)
    logger.info("本机图片评估模式，model=%s size=%s", provider.model, provider.size)
elif IMAGE_MODE == "ark":
    provider = ArkSeedreamProvider(
        api_key=config.ARK_API_KEY,
        model=config.ARK_MODEL,
        base_url=config.ARK_BASE_URL,
        size=config.ARK_SIZE,
        watermark=config.ARK_WATERMARK,
    )
    logger.info("图生图运行在火山方舟 Seedream 模式，model=%s", config.ARK_MODEL)
elif IMAGE_MODE == "dreamina":
    provider = DreaminaCliProvider(
        project_id=config.DREAMINA_PROJECT_ID,
        image_model=config.DREAMINA_IMAGE_MODEL,
        image_resolution=config.DREAMINA_IMAGE_RESOLUTION,
        image_credit_ceiling=config.DREAMINA_IMAGE_CREDIT_CEILING,
        video_model=config.DREAMINA_VIDEO_MODEL,
        video_resolution=config.DREAMINA_VIDEO_RESOLUTION,
        video_duration=config.DREAMINA_VIDEO_DURATION,
        video_credit_ceiling=config.DREAMINA_VIDEO_CREDIT_CEILING,
    )
    logger.info("图生图运行在即梦官方 CLI 模式，model=%s", config.DREAMINA_IMAGE_MODEL)
else:
    provider = MockProvider()
    logger.warning("图生图运行在演示模式(Mock)")

if VIDEO_MODE == "wan_local":
    video_provider = LocalWanProvider(config.WAN_LOCAL_DIR, release_qwen=IMAGE_MODE == "qwen_local")
    logger.info("本机图生视频 model=%s", video_provider.model)
elif VIDEO_MODE == "ark":
    video_provider = ArkSeedanceVideoProvider(
        api_key=config.ARK_API_KEY,
        model=config.ARK_VIDEO_MODEL,
        base_url=config.ARK_BASE_URL,
        resolution=config.ARK_VIDEO_RESOLUTION,
        duration=config.ARK_VIDEO_DURATION,
        ratio=config.ARK_VIDEO_RATIO,
        watermark=config.ARK_WATERMARK,
    )
    logger.info("图生视频运行在火山方舟 Seedance 模式，model=%s", config.ARK_VIDEO_MODEL)
elif VIDEO_MODE == "dreamina":
    video_provider = DreaminaCliProvider(
        project_id=config.DREAMINA_PROJECT_ID,
        image_model=config.DREAMINA_IMAGE_MODEL,
        image_resolution=config.DREAMINA_IMAGE_RESOLUTION,
        image_credit_ceiling=config.DREAMINA_IMAGE_CREDIT_CEILING,
        video_model=config.DREAMINA_VIDEO_MODEL,
        video_resolution=config.DREAMINA_VIDEO_RESOLUTION,
        video_duration=config.DREAMINA_VIDEO_DURATION,
        video_credit_ceiling=config.DREAMINA_VIDEO_CREDIT_CEILING,
    )
    logger.info("图生视频运行在即梦官方 CLI 模式，model=%s", config.DREAMINA_VIDEO_MODEL)
else:
    video_provider = MockVideoProvider()
    logger.warning("图生视频运行在演示模式(MockVideo)")

MAX_IMAGE_BYTES = 15_000_000


PREVIEW_DIR = config.FRONTEND_DIR / "assets" / "previews"


def _preview_url(kind: str, item_id: str) -> str:
    # 视频模板优先使用 mp4/webm 预览；没有则回退 jpg
    if kind == "templates":
        for ext in ("mp4", "webm"):
            path = PREVIEW_DIR / kind / f"{item_id}.{ext}"
            if path.exists():
                return f"/assets/previews/{kind}/{item_id}.{ext}?v={int(path.stat().st_mtime)}"
    path = PREVIEW_DIR / kind / f"{item_id}.jpg"
    if not path.exists():
        return "/assets/previews/base.jpg"
    return f"/assets/previews/{kind}/{item_id}.jpg?v={int(path.stat().st_mtime)}"


def _localize(item: dict, lang: str, codes_map: dict, cats_map: dict) -> dict:
    kind = "templates" if codes_map is VIDEO_TEMPLATE_CODES else "styles"
    return {
        "preview": _preview_url(kind, item["id"]),
        "id": item["id"],
        "code": codes_map.get(item["id"], "000"),
        "emoji": item.get("emoji", "✨"),
        "category": item["category"],
        "category_zh": cats_map.get(item["category"], {}).get("zh", ""),
        "category_en": cats_map.get(item["category"], {}).get("en", ""),
        "name": item["name_zh"] if lang == "zh" else item["name_en"],
        "desc": item["desc_zh"] if lang == "zh" else item["desc_en"],
        "prompt": item.get("qwen_prompt", item["prompt"]) if IMAGE_MODE == "qwen_local" else item["prompt"],
        "negative_prompt": item.get("negative_prompt", DEFAULT_NEGATIVE),
        "duration": (LocalWanProvider.duration if kind == "templates" and VIDEO_MODE == "wan_local"
                     else item.get("duration")),
        "params": item.get("params", {}),
    }


def _request_item(item: dict, prompt_override: str, subject: str = "this person") -> dict:
    override = prompt_override.strip()
    if IMAGE_MODE == "qwen_local" and item.get("qwen_prompt"):
        # Open kiosks can still submit the previous catalog's rendered English prompt.
        instruction = _qwen_prompts().get(item["id"], item["qwen_prompt"])
        defaults = ("", instruction, item["qwen_prompt"], item["prompt"],
                    item["prompt"].replace("{subject}", subject or "this person"))
        if item.get("fixed_prompt") or override in defaults:
            return {**item, "prompt": instruction, "qwen_prompt": instruction, "fixed_prompt": True}
    if item.get("fixed_prompt") or not override:
        return dict(item)
    return {**item, "prompt": override}


def _photo_payload(record: dict) -> dict:
    rel = str(record.get("file_name") or "").replace("\\", "/").lstrip("/")
    media_type = record.get("media_type") or ("video" if rel.lower().endswith(".mp4") else "image")
    media_url = f"/output/{rel}"
    return {
        "code": record["code"],
        "style_id": record["style_id"],
        "style_code": STYLE_CODES.get(record["style_id"], record["style_code"]) if media_type == "image" else record["style_code"],
        "style_name": record.get("style_name") or "",
        "seq": record["seq"],
        "date_key": record["date_key"],
        "created_at": record["created_at"],
        "media_type": media_type,
        "file_name": rel,
        "media_url": media_url,
        "image_url": media_url,
        "video_url": media_url if media_type == "video" else "",
    }


# ---------------- 路由 ----------------
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "mode": IMAGE_MODE if IMAGE_MODE != "mock" else "demo",
        "image_mode": IMAGE_MODE if IMAGE_MODE != "mock" else "demo",
        "video_mode": VIDEO_MODE if VIDEO_MODE != "mock" else "demo",
        "dreamina_cli_installed": bool(config.find_dreamina_bin()),
        "styles": sum(1 for s in STYLES if IMAGE_MODE == "qwen_local" or not s.get("qwen_reference")),
        "video_templates": len(VIDEO_TEMPLATES),
        "model": {
            "ark": config.ARK_MODEL,
            "dreamina": config.DREAMINA_IMAGE_MODEL,
            "qwen_local": LocalQwenProvider.model,
        }.get(IMAGE_MODE, "mock"),
        "video_model": {
            "ark": config.ARK_VIDEO_MODEL,
            "dreamina": config.DREAMINA_VIDEO_MODEL,
            "wan_local": LocalWanProvider.model,
        }.get(VIDEO_MODE, "mock"),
        "pickup_url": config.PICKUP_URL,
    }


@app.get("/api/styles")
def list_styles(lang: str = "zh"):
    current = _qwen_prompts() if IMAGE_MODE == "qwen_local" else {}
    cards = [_localize(s, lang, STYLE_CODES, CATEGORIES) for s in STYLES
             if IMAGE_MODE == "qwen_local" or not s.get("qwen_reference")]
    for card in cards:
        if card["id"] in current:
            card["prompt"] = current[card["id"]]
    return {
        "categories": [{"key": k, "name_zh": v["zh"], "name_en": v["en"]} for k, v in CATEGORIES.items()
                       if k != "portrait" or IMAGE_MODE == "qwen_local"],
        "styles": cards,
    }


@app.get("/api/video-templates")
def list_video_templates(lang: str = "zh"):
    return {
        "categories": [{"key": k, "name_zh": v["zh"], "name_en": v["en"]} for k, v in VIDEO_CATEGORIES.items()],
        "templates": [_localize(t, lang, VIDEO_TEMPLATE_CODES, VIDEO_CATEGORIES) for t in VIDEO_TEMPLATES],
    }


def _finish_saved_job(data, item, subject, record, is_video):
    """编号已经发出。这里只负责把成片写到该编号，失败也保留编号。"""
    kind = "video" if is_video else "image"
    final_path = db.resolve_output_path(record["file_name"])
    final_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = final_path.with_name(f".{final_path.name}.part")
    transform_media = video_provider.transform_video if is_video else provider.transform
    try:
        transform_media(data, item, subject or "this person", tmp_path, on_stage=lambda _stage: None)
        tmp_path.replace(final_path)
        db.set_photo_status(record["code"], "ready")
    except Exception:
        logger.exception("Generation failed (%s) code=%s", kind, record["code"])
        db.set_photo_status(record["code"], "failed")
        raise
    finally:
        tmp_path.unlink(missing_ok=True)


_background_jobs: set[asyncio.Task] = set()
_local_gpu_slot = asyncio.Lock()


def _with_status(record: dict) -> dict:
    payload = _photo_payload(record)
    path = db.resolve_output_path(record.get("file_name") or "")
    status = record.get("status") or ("ready" if path.is_file() else "pending")
    if status != "failed" and not path.is_file():
        status = "pending"
    payload["status"] = status
    if status != "ready":
        payload["media_url"] = ""
        payload["image_url"] = ""
        payload["video_url"] = ""
    return payload


async def _generation_response(request, data, item, subject, item_code, *, is_video):
    record = await run_in_threadpool(
        db.allocate_code,
        item["id"],
        item_code,
        item.get("name_zh") or item["id"],
        "",
        "video" if is_video else "image",
    )
    ticket = _with_status(record)

    async def run_job():
        try:
            args = (data, item, subject, record, is_video)
            mode = VIDEO_MODE if is_video else IMAGE_MODE
            if mode in {"wan_local", "qwen_local"}:
                async with _local_gpu_slot:
                    await run_in_threadpool(_finish_saved_job, *args)
            else:
                await run_in_threadpool(_finish_saved_job, *args)
        except Exception:
            logger.exception("Background generation failed code=%s", record["code"])

    job = asyncio.create_task(run_job())
    _background_jobs.add(job)
    job.add_done_callback(_background_jobs.discard)

    if "application/x-ndjson" not in request.headers.get("accept", ""):
        await asyncio.shield(job)
        fresh = db.get_photo_by_code(record["code"]) or record
        payload = _with_status(fresh)
        if payload["status"] == "failed":
            raise HTTPException(502, "生成失败 / generation failed")
        mode = VIDEO_MODE if is_video else IMAGE_MODE
        payload["mode"] = mode if mode != "mock" else "demo"
        return payload

    async def stream():
        yield json.dumps({"ticket": ticket}, ensure_ascii=False) + "\n"
        await asyncio.shield(job)
        fresh = db.get_photo_by_code(record["code"]) or record
        payload = _with_status(fresh)
        mode = VIDEO_MODE if is_video else IMAGE_MODE
        payload["mode"] = mode if mode != "mock" else "demo"
        if payload["status"] == "failed":
            yield json.dumps({"error": "生成失败，请记下编号后联系现场"}, ensure_ascii=False) + "\n"
        else:
            yield json.dumps({"result": payload}, ensure_ascii=False) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def _require_local_request(request: Request):
    origin = request.headers.get("origin")
    if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or (origin and origin != str(request.base_url).rstrip("/"))):
        raise HTTPException(403, "本机评估仅支持本机同源请求")


@app.post("/api/transform")
async def transform(
    request: Request,
    image: UploadFile = File(...),
    style_id: str = Form(...),
    subject: str = Form("this person"),
    prompt: str = Form(""),
):
    if IMAGE_MODE == "qwen_local":
        _require_local_request(request)
    if style_id not in STYLE_MAP or (STYLE_MAP[style_id].get("qwen_reference") and IMAGE_MODE != "qwen_local"):
        raise HTTPException(404, f"未知风格 / unknown style: {style_id}")

    data = await image.read()
    if not data:
        raise HTTPException(400, "空图片 / empty image")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "图片过大，请压缩到 15MB 以内 / image too large (max 15MB)")

    style = _request_item(STYLE_MAP[style_id], prompt, subject)
    style_code = STYLE_CODES[style_id]
    logger.info("transform image style=%s code=%s prompt=%r", style_id, style_code, style["prompt"][:120])

    return await _generation_response(request, data, style, subject, style_code, is_video=False)


@app.post("/api/transform-video")
async def transform_video(
    request: Request,
    image: UploadFile = File(...),
    template_id: str = Form(...),
    subject: str = Form("this person"),
    prompt: str = Form(""),
):
    if VIDEO_MODE == "wan_local":
        _require_local_request(request)
    if template_id not in VIDEO_TEMPLATE_MAP:
        raise HTTPException(404, f"未知视频模板 / unknown video template: {template_id}")

    data = await image.read()
    if not data:
        raise HTTPException(400, "空图片 / empty image")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "图片过大，请压缩到 15MB 以内 / image too large (max 15MB)")

    template = _request_item(VIDEO_TEMPLATE_MAP[template_id], prompt)
    template_code = VIDEO_TEMPLATE_CODES[template_id]
    logger.info("transform video template=%s code=%s prompt=%r", template_id, template_code, template["prompt"][:120])

    return await _generation_response(request, data, template, subject, template_code, is_video=True)


@app.get("/api/photos/{code}")
def get_photo(code: str):
    record = db.get_photo_by_code(code)
    if not record:
        raise HTTPException(404, "未找到该编号 / code not found")
    return _with_status(record)


# ---------------- 静态资源 / 页面 ----------------
app.mount("/output", StaticFiles(directory=str(config.OUTPUT_DIR)), name="output")
app.mount("/assets", StaticFiles(directory=str(config.FRONTEND_DIR / "assets")), name="assets")


@app.get("/portrait/content", include_in_schema=False)
def portrait_content():
    return FileResponse(
        config.FRONTEND_DIR / "index.html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/pickup")
@app.get("/pickup/")
@app.get("/portrait/pickup")
def pickup_redirect():
    """体验站不再内嵌取件页，统一跳转到独立取件项目。"""
    target = f"{config.PICKUP_URL}/portrait"
    return RedirectResponse(url=target, status_code=307)


@app.get("/")
@app.get("/portrait")
def portrait_page():
    return FileResponse(
        config.FRONTEND_DIR / "portrait.html",
        headers={"Cache-Control": "no-cache"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=config.PORT, reload=True)
