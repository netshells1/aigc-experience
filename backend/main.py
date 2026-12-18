"""AIGC Experience —— 照片 + 提示词 → 百种风格 & 动态视频

FastAPI 服务：
  GET  /api/health
  GET  /api/styles           图片风格列表（001–023）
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
import time
import uuid

import yaml
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, db
from .providers import (
    ArkSeedanceVideoProvider,
    ArkSeedreamProvider,
    DreaminaCliProvider,
    MockProvider,
    MockVideoProvider,
    QwenComfyProvider,
    WanComfyProvider,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger("aigc_experience")

app = FastAPI(title="AIGC Experience", version="1.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

db.init_db()

# ---------------- 加载图片风格库 ----------------
with open(config.STYLES_FILE, encoding="utf-8") as f:
    LIBRARY = yaml.safe_load(f)
STYLES = sorted(LIBRARY["styles"], key=lambda item: not item.get("pinned", False))
STYLE_MAP = {s["id"]: s for s in STYLES}
STYLE_CODES = {s["id"]: f"{i:03d}" for i, s in enumerate(STYLES, start=1)}
DEFAULT_NEGATIVE = LIBRARY.get("common_negative", "")

CATEGORIES = {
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

if IMAGE_MODE == "ark":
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
elif IMAGE_MODE == "qwen":
    provider = QwenComfyProvider(
        base_url=config.COMFYUI_URL,
        steps=config.QWEN_STEPS,
        cfg=config.QWEN_CFG,
        resolution=config.QWEN_RESOLUTION,
        sampler_name=config.QWEN_SAMPLER,
        scheduler=config.QWEN_SCHEDULER,
        timeout_sec=config.QWEN_TIMEOUT_SEC,
        unet_name=config.QWEN_UNET_NAME,
        clip_device=config.QWEN_CLIP_DEVICE,
        cache_device=config.QWEN_CACHE_DEVICE,
    )
    logger.info(
        "图生图运行在本机 Qwen-Image-2.1 ComfyUI 模式，url=%s steps=%s res=%s",
        config.COMFYUI_URL,
        config.QWEN_STEPS,
        config.QWEN_RESOLUTION,
    )
else:
    provider = MockProvider()
    logger.warning("图生图运行在演示模式(Mock)")

if VIDEO_MODE == "ark":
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
elif VIDEO_MODE == "wan":
    video_provider = WanComfyProvider(
        base_url=config.COMFYUI_URL,
        steps=config.WAN_STEPS,
        cfg=config.WAN_CFG,
        sampler_name=config.WAN_SAMPLER,
        scheduler=config.WAN_SCHEDULER,
        shift=config.WAN_SHIFT,
        fps=config.WAN_FPS,
        width=config.WAN_WIDTH,
        height=config.WAN_HEIGHT,
        length=config.WAN_LENGTH,
        timeout_sec=config.WAN_TIMEOUT_SEC,
        unet_name=config.WAN_UNET_NAME,
        clip_name=config.WAN_CLIP_NAME,
        vae_name=config.WAN_VAE_NAME,
    )
    logger.info(
        "图生视频运行在本机 Wan 2.2 TI2V-5B ComfyUI 模式，url=%s %dx%d len=%d",
        config.COMFYUI_URL, config.WAN_WIDTH, config.WAN_HEIGHT, config.WAN_LENGTH,
    )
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
        "prompt": item["prompt"],
        "negative_prompt": item.get("negative_prompt", DEFAULT_NEGATIVE),
        "duration": item.get("duration"),
        "params": item.get("params", {}),
    }


def _request_item(item: dict, prompt_override: str) -> dict:
    if item.get("fixed_prompt") or not prompt_override.strip():
        return dict(item)
    return {**item, "prompt": prompt_override.strip()}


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
        "styles": len(STYLES),
        "video_templates": len(VIDEO_TEMPLATES),
        "model": (
            config.ARK_MODEL
            if IMAGE_MODE == "ark"
            else (config.DREAMINA_IMAGE_MODEL if IMAGE_MODE == "dreamina" else (config.QWEN_UNET_NAME if IMAGE_MODE == "qwen" else "mock"))
        ),
        "video_model": (
            config.ARK_VIDEO_MODEL
            if VIDEO_MODE == "ark"
            else (
                config.DREAMINA_VIDEO_MODEL
                if VIDEO_MODE == "dreamina"
                else (config.WAN_UNET_NAME if VIDEO_MODE == "wan" else "mock")
            )
        ),
        "pickup_url": config.PICKUP_URL,
    }


@app.get("/api/styles")
def list_styles(lang: str = "zh"):
    return {
        "categories": [{"key": k, "name_zh": v["zh"], "name_en": v["en"]} for k, v in CATEGORIES.items()],
        "styles": [_localize(s, lang, STYLE_CODES, CATEGORIES) for s in STYLES],
    }


@app.get("/api/video-templates")
def list_video_templates(lang: str = "zh"):
    return {
        "categories": [{"key": k, "name_zh": v["zh"], "name_en": v["en"]} for k, v in VIDEO_CATEGORIES.items()],
        "templates": [_localize(t, lang, VIDEO_TEMPLATE_CODES, VIDEO_CATEGORIES) for t in VIDEO_TEMPLATES],
    }


def _generate_and_save(data, item, subject, item_code, is_video, on_stage):
    item_id = item["id"]
    kind = "video" if is_video else "image"
    tmp_dir = config.OUTPUT_DIR / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    suffix = ".mp4" if is_video else ".jpg"
    tmp_path = tmp_dir / f"{item_id}_{uuid.uuid4().hex[:8]}{suffix}"
    transform_media = video_provider.transform_video if is_video else provider.transform
    t0 = time.perf_counter()
    try:
        try:
            transform_media(data, item, subject or "this person", tmp_path, on_stage=on_stage)
        except Exception as exc:
            logger.exception("Generation failed (%s)", kind)
            raise HTTPException(502, f"生成失败 / generation failed: {exc}") from exc
        try:
            record = db.allocate_code(item_id, item_code, item.get("name_zh") or item_id, media_type=kind)
            final_path = db.resolve_output_path(record["file_name"])
            final_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.replace(final_path)
        except Exception as exc:
            logger.exception("Failed to save result")
            raise HTTPException(500, f"登记编号失败 / failed to allocate code: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    duration_sec = round(time.perf_counter() - t0, 1)
    mode = VIDEO_MODE if is_video else IMAGE_MODE
    result = {
        **_photo_payload(record),
        "mode": mode if mode != "mock" else "demo",
        "duration_sec": duration_sec,
    }
    if is_video:
        result["template_id"] = item_id
    logger.info("generation done kind=%s id=%s duration_sec=%s", kind, item_id, duration_sec)
    return result


async def _generation_response(request, data, item, subject, item_code, *, is_video):
    args = (data, item, subject, item_code, is_video)
    if "application/x-ndjson" not in request.headers.get("accept", ""):
        return await run_in_threadpool(_generate_and_save, *args, lambda stage: None)

    async def stream():
        loop = asyncio.get_running_loop()
        events = asyncio.Queue()

        def report(stage):
            payload = stage if isinstance(stage, dict) else {"stage": stage}
            loop.call_soon_threadsafe(events.put_nowait, payload)

        async def produce():
            try:
                result = await run_in_threadpool(_generate_and_save, *args, report)
                events.put_nowait({"result": result})
            except HTTPException as exc:
                events.put_nowait({"error": exc.detail})
            except Exception:
                logger.exception("Generation stream failed")
                events.put_nowait({"error": "生成失败 / generation failed"})

        worker = asyncio.create_task(produce())
        try:
            yield '{"stage":"preparing"}\n'
            while True:
                event = await events.get()
                yield json.dumps(event, ensure_ascii=False) + "\n"
                if "result" in event or "error" in event:
                    break
        finally:
            await asyncio.shield(worker)

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/api/transform")
async def transform(
    request: Request,
    image: UploadFile = File(...),
    style_id: str = Form(...),
    subject: str = Form("this person"),
    prompt: str = Form(""),
):
    if style_id not in STYLE_MAP:
        raise HTTPException(404, f"未知风格 / unknown style: {style_id}")

    data = await image.read()
    if not data:
        raise HTTPException(400, "空图片 / empty image")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "图片过大，请压缩到 15MB 以内 / image too large (max 15MB)")

    style = _request_item(STYLE_MAP[style_id], prompt)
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
    file_path = db.resolve_output_path(record["file_name"])
    if not file_path.exists():
        raise HTTPException(404, "媒体文件不存在 / media file missing")
    return _photo_payload(record)


# ---------------- 静态资源 / 页面 ----------------
class _NoCacheStaticFiles(StaticFiles):
    """静态资源禁用缓存，保证前端改动刷新即生效。"""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response


app.mount("/output", StaticFiles(directory=str(config.OUTPUT_DIR)), name="output")
app.mount("/assets", _NoCacheStaticFiles(directory=str(config.FRONTEND_DIR / "assets")), name="assets")


@app.get("/")
def index():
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


@app.get("/portrait")
def portrait_page():
    return FileResponse(
        config.FRONTEND_DIR / "portrait.html",
        headers={"Cache-Control": "no-cache"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=config.PORT, reload=True)
