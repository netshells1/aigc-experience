"""生成 Provider / Generation providers.

图生图（transform）：
  - ArkSeedreamProvider      火山方舟 Seedream（OpenAI 兼容 images.generate）
  - DreaminaCliProvider      即梦官方 dreamina-canvas CLI（消耗即梦账号个人积分）
  - QwenComfyProvider        本机 ComfyUI + Qwen-Image-2.1 GGUF 图生图
  - MockProvider             本地演示滤镜（未配置密钥时）

图生视频（transform_video）：
  - ArkSeedanceVideoProvider 火山方舟 Seedance（异步任务 /contents/generations/tasks）
  - DreaminaCliProvider      即梦官方 dreamina-canvas CLI（消耗即梦账号个人积分）
  - MockVideoProvider        本地演示动态视频（FFmpeg 合成平滑推镜 MP4）
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from . import config

logger = logging.getLogger(__name__)


def _ignore_stage(stage: str) -> None:
    pass


class BaseProvider:
    def transform(self, image_bytes: bytes, style: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        raise NotImplementedError


class BaseVideoProvider:
    def transform_video(self, image_bytes: bytes, template: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        raise NotImplementedError


def _prepare_jpeg_with_size(image_bytes: bytes, max_side: int = 2048, quality: int = 92) -> tuple[bytes, int, int]:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue(), img.width, img.height


def _prepare_jpeg_bytes(image_bytes: bytes, max_side: int = 2048, quality: int = 92) -> bytes:
    raw, _, _ = _prepare_jpeg_with_size(image_bytes, max_side=max_side, quality=quality)
    return raw


def _save_result_photo(image: Image.Image, out_path: Path) -> None:
    photo = ImageOps.exif_transpose(image).convert("RGB")
    short_edge = min(photo.size)
    if short_edge > 480:
        size = tuple(round(edge * 480 / short_edge) for edge in photo.size)
        photo = photo.resize(size, Image.Resampling.LANCZOS)
    photo.save(out_path, "JPEG", quality=92)


def _nearest_canvas_ratio(width: int, height: int) -> str:
    """根据原图宽高匹配即梦图片/视频模型通用的标准比例。"""
    if width <= 0 or height <= 0:
        return "3:4"
    aspect = width / height
    candidates = [
        ("1:1", 1.0),
        ("3:4", 3.0 / 4.0),
        ("4:3", 4.0 / 3.0),
        ("9:16", 9.0 / 16.0),
        ("16:9", 16.0 / 9.0),
    ]
    return min(candidates, key=lambda item: abs(aspect - item[1]))[0]


def _to_jpeg_data_url(image_bytes: bytes, max_side: int = 2048, quality: int = 92) -> str:
    raw = _prepare_jpeg_bytes(image_bytes, max_side=max_side, quality=quality)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _build_style_prompt(style: dict, subject: str) -> str:
    if style.get("fixed_prompt"):
        return style["prompt"]
    raw = style["prompt"].format(subject=subject or "this person")
    name = style.get("name_zh") or style.get("name") or style.get("id", "")
    text = (
        f"将整张照片整体改造成{name}风格，不要只改人像。"
        f"背景、场景、环境光影、道具与氛围都要同步变为该风格世界；"
        f"人物身份与面部特征保持可识别，但服装质感、周围环境与画面氛围都要明显变化；"
        f"必须能清楚看出原图人物的样貌：五官比例、脸型、发型与辨识特征尽量贴近原片，不要换脸或美化成另一个人；"
        f"避免原图背景原样保留，画面整体风格统一。"
        f"{raw}"
    )
    return text[:1000]


def _qwen_style_detail(style: dict) -> str:
    """优先用 styles.yaml 的 qwen_detail；否则回退到名称/描述标签。"""
    detail = str(style.get("qwen_detail") or "").strip()
    if detail:
        return detail[:1300]
    parts: list[str] = []
    for key in ("name_zh", "name_en", "desc_zh", "desc_en"):
        val = str(style.get(key) or "").strip()
        if val:
            parts.append(val)
    return ", ".join(parts)[:500]


def _build_qwen_edit_prompt(style: dict, subject: str) -> str:
    """Qwen-Image-2.1：画面风格第一；脸部可大幅风格化并改视角；禁止抠图。"""
    del subject  # 参考图只作题材起点，风格优先
    name = style.get("name_zh") or style.get("name") or style.get("id", "")
    detail = _qwen_style_detail(style)
    text = (
        f"Edit <image1> into a fully restyled「{name}」portrait — not a photo cutout. "
        f"PRIORITY #1 is matching the「{name}」visual style of the whole image "
        f"(face rendering, face angle, pose, costume, materials, lighting and background). "
        f"Style fidelity beats strict photo likeness: do NOT keep the source photoreal face as-is. "
        f"The face MUST be redrawn in full「{name}」face language with rich style FX "
        f"(eyes, brows, skin/makeup finish, lips, highlights, hair). "
        f"Face camera angle MAY change a lot — three-quarter, profile, looking up/down, turned away, "
        f"dramatic tilt — choose whatever angle best serves the composition; "
        f"do not lock to the source face angle or expression. "
        f"Only a light identity hint from <image1> is enough (rough gender/age vibe); "
        f"never paste the original face, and never sacrifice style to chase exact likeness. "
        f"Do NOT paste, mask, or composite the original photo person onto a new background. "
        f"Do NOT keep original wardrobe, source-photo lighting, or the exact original pose as-is. "
        f"Pose can change a lot when it fits「{name}」—including large shifts in stance, limbs, sitting/standing, "
        f"action or dramatic body language. "
        f"Keep head-to-body proportions harmonious and style-correct for「{name}」: "
        f"head size, neck, shoulders and torso balanced — no pasted photo head, no broken anatomy. "
        f"The person must feel naturally embedded in the scene: matching color grade, lighting direction, "
        f"shadows, depth of field and atmosphere — no cutout edge, no floating subject, no abrupt mismatch. "
        f"MANDATORY full background replacement: invent a complete new「{name}」environment with clear scenic depth "
        f"(foreground / midground / background). Erase 100% of the source photo surroundings — "
        f"no original room, wall, ceiling, furniture, street, outdoor scenery, doorway, window view, "
        f"curtain, floor, or any leftover source backdrop pixels. "
        f"Style details: {detail}."
    )
    return text[:2800]


_QWEN_NEGATIVE = (
    "photo cutout, cutout paste, masked original photo, face sticker, identity collage, "
    "photoreal source face unchanged, locked source face angle, passport face paste, "
    "background-only edit, keep original clothes, keep original photo lighting, "
    "rigid copy of original pose, stiff passport pose pasted into scene, forced identical source pose, "
    "unchanged photoreal face pasted on new background, floating subject, hard cutout edges, "
    "mismatched lighting, subject not blending into scene, abrupt composite, "
    "disproportionate head, oversized head on tiny body, tiny head on huge body, "
    "pasted photo head, broken anatomy, mismatched head-body scale, "
    "original photo background, keep source background, unchanged room background, "
    "same indoor room, same wall, same furniture, same street, leftover source backdrop, "
    "partial background swap, background unchanged, empty plain leftover photo bg, "
    "style ignored, out-of-style photoreal face, deformed face, blurry, low quality"
)


def _build_video_prompt(template: dict, subject: str) -> str:
    if template.get("fixed_prompt"):
        return template["prompt"]
    raw = template["prompt"].format(subject=subject or "this person")
    name = template.get("name_zh") or template.get("name") or "所选"
    text = (
        f"做一条 15 秒成片。第 1 帧就已经在「{name}」场景里，不要从原照片背景淡入。"
        f"照片只用来认人。若提供了 5 秒参考片，只学习它的动作节奏和创意，不要把 15 秒都做成同一种运镜。"
        f"0–5 秒：完成这个核心画面：{raw}"
        f"5–10 秒：换成一个新的可见动作，可以是手势、表情变化，或人物和场景发生一次互动。机位停住或只轻轻动一下。"
        f"10–15 秒：动作收住，人物看向镜头并停稳，让环境继续有氛围，但不要再移动摄像机。"
        f"禁止全程环绕、全程推轨、来回重复同一种镜头运动，也禁止人物僵住只让背景转。"
    )
    return text.strip()[:2000]


def _fit_wan_size(image_bytes: bytes, max_width: int, max_height: int) -> tuple[int, int]:
    """按原图宽高比在 max 范围内缩放，返回 16 的倍数尺寸（Wan 要求）。"""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(image_bytes)) as im:
            w, h = im.size
    except Exception:
        return max_width, max_height
    if not w or not h:
        return max_width, max_height
    aspect = w / h
    # 以高度为基准，宽度不超过上限；横图则以宽度为基准
    height = max_height
    width = height * aspect
    if width > max_width:
        width = max_width
        height = width / aspect
    width = max(16, int(round(width / 16)) * 16)
    height = max(16, int(round(height / 16)) * 16)
    return width, height


def _build_wan_prompt(template: dict, subject: str) -> str:
    """Wan 2.2 的提示词：像官方示例一样，用一段自然语言描述画面、动作、运镜与光影。"""
    if template.get("fixed_prompt"):
        return template["prompt"]
    who = subject or "this person"
    raw = template["prompt"].format(subject=who)
    name = template.get("name_zh") or template.get("name") or ""
    desc = template.get("desc_zh") or template.get("desc") or ""
    # 风格名/描述只作为氛围线索，不写成「场景主题：xxx」的元指令
    theme = ""
    if name or desc:
        theme = f"{name}，{desc}。" if desc else f"{name}。"
    text = (
        f"{theme}{raw} "
        f"{who}与参考照片是同一个人，五官、脸型、发型和辨识特征保持一致，"
        f"人物自然地站在新场景中，原照片的背景和室内环境被完整替换为主题相符的环境。"
        f"半身构图，头身比自然，人物占画面约三分之二高度。"
        f"动作缓慢连贯，表情与眼神有细微变化，发丝随微风轻动。"
        f"镜头平稳缓慢地推进，浅景深，焦点在人物面部。"
        f"柔和的电影级布光，色彩统一，画面高细节、清晰稳定，无闪烁与变形。"
    )
    return text.strip()[:1000]


def _build_wan_negative(template: dict) -> str:
    base = (
        "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，"
        "最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，"
        "画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，"
        "杂乱的背景，三条腿，背景人很多，倒着走，"
        "原照片背景，原样保留的室内环境，同一面墙，同一件家具，抠图像素边，人物漂浮，"
        "大头贴脸特写，人物顶满画面，人物过小，头身比例失调，头部过大，身体过小，"
        "额外生成的机甲，旁边多出一台机器人，机甲与人分离，悬浮的盔甲，第二个人物，重复的人物，"
        "光线不匹配，脸部模糊，换脸，五官崩坏"
    )
    extra = str(template.get("negative_prompt") or "").strip()
    return f"{base}，{extra}" if extra else base


def _download_to_path(url: str, out_path: Path, timeout: int = 180) -> None:
    import httpx

    r = httpx.get(url, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    out_path.write_bytes(r.content)


# =============================================================================
# 1. 火山方舟 Ark —— Seedream 图生图 & Seedance 图生视频
# =============================================================================
class ArkSeedreamProvider(BaseProvider):
    """火山方舟图片生成：https://ark.cn-beijing.volces.com/api/v3"""

    def __init__(
        self,
        api_key: str,
        model: str = "doubao-seedream-5-0-flash-260915",
        base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
        size: str = "2K",
        watermark: bool = True,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.size = size
        self.watermark = watermark

    def _client(self):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("缺少 openai SDK，请执行：.venv/Scripts/pip install openai") from exc
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    def transform(self, image_bytes: bytes, style: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        client = self._client()
        prompt = _build_style_prompt(style, subject)
        image_data = _to_jpeg_data_url(image_bytes, max_side=2048, quality=92)
        logger.info("ark seedream model=%s size=%s prompt=%r", self.model, self.size, prompt[:120])

        on_stage("rendering")
        try:
            resp = client.images.generate(
                model=self.model,
                prompt=prompt,
                size=self.size,
                response_format="url",
                extra_body={
                    "image": image_data,
                    "watermark": self.watermark,
                },
            )
        except Exception as exc:
            raise RuntimeError(f"方舟 Seedream 调用失败：{exc}") from exc

        if not resp.data:
            raise RuntimeError(f"方舟 Seedream 无返回图片：{resp!r}")

        on_stage("saving")
        item = resp.data[0]
        url = getattr(item, "url", None)
        b64_json = getattr(item, "b64_json", None)

        if url:
            _download_to_path(url, out_path, timeout=120)
            raw = out_path.read_bytes()
        elif b64_json:
            raw = base64.b64decode(b64_json)
        else:
            raise RuntimeError(f"方舟 Seedream 返回格式异常：{item!r}")
        with Image.open(io.BytesIO(raw)) as image:
            _save_result_photo(image, out_path)


class ArkSeedanceVideoProvider(BaseVideoProvider):
    """火山方舟图生视频（异步任务）：POST/GET /contents/generations/tasks"""

    def __init__(
        self,
        api_key: str,
        model: str = "doubao-seedance-1-5-pro-251215",
        base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
        resolution: str = "720p",
        duration: int = 5,
        ratio: str = "adaptive",
        watermark: bool = True,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.resolution = resolution
        self.duration = duration
        self.ratio = ratio
        self.watermark = watermark

    @staticmethod
    def _extract_video_url(payload: Any) -> Optional[str]:
        if isinstance(payload, dict):
            content = payload.get("content")
            if isinstance(content, dict) and isinstance(content.get("video_url"), str):
                return content["video_url"]
            if isinstance(payload.get("video_url"), str):
                return payload["video_url"]
            for val in payload.values():
                found = ArkSeedanceVideoProvider._extract_video_url(val)
                if found:
                    return found
        elif isinstance(payload, list):
            for item in payload:
                found = ArkSeedanceVideoProvider._extract_video_url(item)
                if found:
                    return found
        return None

    def transform_video(self, image_bytes: bytes, template: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        import httpx

        prompt = _build_video_prompt(template, subject)
        duration = int(template.get("duration") or self.duration or 5)
        image_data = _to_jpeg_data_url(image_bytes, max_side=1280, quality=90)
        tasks_url = f"{self.base_url}/contents/generations/tasks"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_data}},
            ],
            "resolution": self.resolution,
            "ratio": self.ratio,
            "duration": duration,
            "watermark": self.watermark,
        }

        logger.info(
            "ark seedance submit model=%s res=%s dur=%ss prompt=%r",
            self.model,
            self.resolution,
            duration,
            prompt[:120],
        )

        with httpx.Client(timeout=60, follow_redirects=True) as client:
            resp = client.post(tasks_url, headers=headers, json=payload)
            if resp.status_code == 400:
                inline_prompt = (
                    f"{prompt} --resolution {self.resolution} "
                    f"--duration {duration} --ratio {self.ratio} "
                    f"--watermark {'true' if self.watermark else 'false'}"
                )
                fallback_payload = {
                    "model": self.model,
                    "content": [
                        {"type": "text", "text": inline_prompt},
                        {"type": "image_url", "image_url": {"url": image_data}},
                    ],
                }
                retry_resp = client.post(tasks_url, headers=headers, json=fallback_payload)
                if retry_resp.status_code < 400 or resp.status_code == 400:
                    resp = retry_resp

            if resp.status_code >= 400:
                detail = resp.text[:400]
                hint = ""
                if "ModelNotOpen" in detail or resp.status_code == 404:
                    hint = (
                        f"（请确认火山方舟控制台已开通视频模型 {self.model}，"
                        f"或在 .env 中修改 ARK_VIDEO_MODEL / 切换 VIDEO_PROVIDER=dreamina）"
                    )
                elif "AccountOverdue" in detail or "Quota" in detail or resp.status_code == 429:
                    hint = "（火山方舟账户余额不足或达到限额，可在 .env 设置 VIDEO_PROVIDER=dreamina 切换即梦积分）"
                raise RuntimeError(f"方舟视频任务提交失败 (HTTP {resp.status_code}): {detail}{hint}")

            task_info = resp.json()
            task_id = task_info.get("id")
            if not task_id:
                raise RuntimeError(f"方舟视频任务未返回 id：{task_info!r}")

            logger.info("ark seedance task_id=%s polling...", task_id)
            on_stage("rendering")
            query_url = f"{tasks_url}/{task_id}"
            deadline = time.monotonic() + 360
            while time.monotonic() < deadline:
                time.sleep(4)
                q_resp = client.get(query_url, headers=headers)
                if q_resp.status_code >= 500:
                    continue
                if q_resp.status_code >= 400:
                    raise RuntimeError(f"查询视频任务失败 (HTTP {q_resp.status_code}): {q_resp.text[:300]}")

                q_data = q_resp.json()
                status = str(q_data.get("status") or "").lower()
                logger.info("ark seedance task_id=%s status=%s", task_id, status)

                if status == "succeeded":
                    video_url = self._extract_video_url(q_data)
                    if not video_url:
                        raise RuntimeError(f"视频任务已完成但未找到 video_url：{q_data!r}")
                    on_stage("saving")
                    _download_to_path(video_url, out_path, timeout=180)
                    return

                if status in {"failed", "expired", "cancelled", "canceled"}:
                    err_info = q_data.get("error") or q_data
                    raise RuntimeError(f"方舟视频生成失败（status={status}）：{err_info}")

            raise RuntimeError(f"方舟视频生成超时（Task ID: {task_id}），请稍后重试")


# =============================================================================
# 2. 即梦官方 CLI（dreamina-canvas v1.5+）—— 消耗即梦账号个人积分
# =============================================================================
class DreaminaCliProvider(BaseProvider, BaseVideoProvider):
    """通过即梦官方 dreamina-canvas CLI 调用图生图（i2i）与图生视频（m2v 参考图）。"""

    def __init__(
        self,
        project_id: str = "",
        image_model: str = "high_aes_general_v50_flash",
        image_resolution: str = "1.5K",
        image_credit_ceiling: int = 50,
        video_model: str = "seedance_2.5_flash",
        video_resolution: str = "480p",
        video_duration: int = 5,
        video_credit_ceiling: int = 300,
    ):
        self.project_id = project_id.strip()
        self.image_model = image_model.strip() or "high_aes_general_v50_flash"
        self.image_resolution = self._normalize_image_res(image_resolution)
        self.image_credit_ceiling = max(1, int(image_credit_ceiling))
        self.video_model = video_model.strip() or "seedance_2.5_flash"
        self.video_resolution = self._normalize_video_res(self.video_model, video_resolution)
        self.video_duration = max(4, int(video_duration))
        self.video_credit_ceiling = max(1, int(video_credit_ceiling))
        self._motion_ref_ids: dict[str, str] = {}

    @staticmethod
    def _normalize_image_res(res: str) -> str:
        return (res or "").strip().upper() or "1.5K"

    @staticmethod
    def _normalize_video_res(model: str, res: str) -> str:
        val = (res or "480p").strip()
        m = (model or "").lower()
        # Seedance 系列与 Vidu Q2/Q3 使用小写（720p / 1080p），其余模型使用大写（720P / 1080P）
        if m.startswith("seedance_") or m in {"dreamina_vidu_q2", "dreamina_vidu_q3"}:
            return val.lower()
        return val.upper()

    @staticmethod
    def _require_bin() -> str:
        bin_path = config.find_dreamina_bin()
        if not bin_path:
            raise RuntimeError(
                "未检测到即梦官方 dreamina-canvas CLI。请先在 PowerShell 执行安装并登录：\n"
                "1) irm https://jimeng.jianying.com/canvas-cli/install.ps1 | iex\n"
                "2) dreamina-canvas auth login"
            )
        return bin_path

    @staticmethod
    def _run_json(cmd: list[str], timeout: int = 180) -> tuple[int, dict[str, Any], str]:
        env = {**os.environ, "PYTHONUTF8": "1"}
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        combined = f"{stdout}\n{stderr}".strip()
        parsed: dict[str, Any] = {}
        for candidate in (stdout, combined):
            if not candidate:
                continue
            try:
                obj = json.loads(candidate)
                if isinstance(obj, dict):
                    parsed = obj
                    break
            except Exception:
                # 尝试抓取最后一段 JSON 对象
                idx = candidate.find("{")
                if idx >= 0:
                    try:
                        obj, _ = json.JSONDecoder().raw_decode(candidate[idx:])
                        if isinstance(obj, dict):
                            parsed = obj
                            break
                    except Exception:
                        pass
        return proc.returncode, parsed, combined

    @staticmethod
    def _format_cli_error(code: int, payload: dict[str, Any], raw: str, ceiling: int = 0, is_video: bool = False) -> str:
        if code == 11 or payload.get("error", {}).get("code") == 3:
            return "即梦 CLI 登录授权已过期或尚未登录，请在终端执行 `dreamina-canvas auth login` 完成授权。"

        if code == 10 or "creditConfirmation" in payload:
            cc = payload.get("creditConfirmation") or {}
            min_ceil = cc.get("minimumCreditCeiling")
            env_key = "DREAMINA_VIDEO_CREDIT_CEILING" if is_video else "DREAMINA_IMAGE_CREDIT_CEILING"
            if min_ceil is not None:
                return (
                    f"本次生成预计最多消耗 {min_ceil} 即梦积分，超过当前单次积分上限（{ceiling}）。"
                    f"如需允许，请在 .env 中调高 {env_key}={min_ceil} 后重启服务。"
                )
            return f"即梦服务端要求人工确认本次积分消耗，请检查账户积分余额或调整 .env 中的 {env_key}。"

        err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
        msg = err.get("message") or ""
        diags = err.get("diagnostics") if isinstance(err.get("diagnostics"), list) else []
        details = "；".join(str(d.get("detail", "")) for d in diags if isinstance(d, dict) and d.get("detail"))
        summary = " — ".join(part for part in (msg, details) if part)
        return summary or (raw[:350] if raw else f"exit code {code}")

    def _ensure_project_id(self, bin_path: str) -> str:
        if self.project_id:
            return self.project_id

        rc, payload, raw = self._run_json(
            [bin_path, "canvas", "current", "--non-interactive", "--format", "json"],
            timeout=30,
        )
        if rc != 0 or not payload.get("ok"):
            raise RuntimeError(f"查询即梦画布失败：{self._format_cli_error(rc, payload, raw)}")

        cur = (payload.get("data") or {}).get("currentCanvas")
        if isinstance(cur, dict):
            proj = (cur.get("canvas") if isinstance(cur.get("canvas"), dict) else cur).get("projectId")
            if isinstance(proj, str) and proj.strip():
                self.project_id = proj.strip()
                return self.project_id

        rc, payload, raw = self._run_json(
            [bin_path, "canvas", "create", "AIGC-Experience", "--use", "--non-interactive", "--format", "json"],
            timeout=30,
        )
        if rc != 0 or not payload.get("ok"):
            raise RuntimeError(f"创建即梦画布失败：{self._format_cli_error(rc, payload, raw)}")

        proj = ((payload.get("data") or {}).get("project") or {}).get("projectId")
        if not isinstance(proj, str) or not proj.strip():
            raise RuntimeError(f"创建即梦画布未返回 projectId：{payload!r}")
        self.project_id = proj.strip()
        return self.project_id

    def _upload_reference(self, bin_path: str, project_id: str, file_path: Path) -> str:
        rc, payload, raw = self._run_json(
            [
                bin_path,
                "resource",
                "upload",
                "--project-id",
                project_id,
                "--file",
                str(file_path),
                "--non-interactive",
                "--format",
                "json",
            ],
            timeout=90,
        )
        if rc != 0 or not payload.get("ok"):
            raise RuntimeError(f"上传参考照片至即梦失败：{self._format_cli_error(rc, payload, raw)}")
        res_id = (payload.get("data") or {}).get("resourceId")
        if not isinstance(res_id, str) or not res_id.strip():
            raise RuntimeError(f"即梦上传素材未返回 resourceId：{payload!r}")
        return res_id.strip()

    def _motion_reference_id(self, bin_path: str, project_id: str, template_id: str) -> str:
        """模板自带的 5 秒预览片，用作动作参考。同一进程内只上传一次。"""
        key = f"{project_id}:{template_id}"
        cached = self._motion_ref_ids.get(key)
        if cached:
            return cached
        path = config.FRONTEND_DIR / "assets" / "previews" / "templates" / f"{template_id}.mp4"
        if not path.is_file() or path.stat().st_size < 1000:
            return ""
        ref_id = self._upload_reference(bin_path, project_id, path)
        self._motion_ref_ids[key] = ref_id
        return ref_id

    @staticmethod
    def _is_transient_cli_failure(rc: int, payload: dict[str, Any], raw: str) -> bool:
        """网络抖动或即梦 CLI 进程崩溃时，等待和下载可以安全重试。"""
        if rc < 0 or rc > 255:
            return True
        text = f"{raw} {payload}".lower()
        markers = (
            "could not be established",
            "connection",
            "network",
            "no final result was observed",
            "timeout",
            "temporarily",
            "unavailable",
            "tls",
            "reset by peer",
            "eof",
            "i/o timeout",
        )
        return any(marker in text for marker in markers)

    def _run_json_retry(
        self,
        cmd: list[str],
        timeout: int,
        attempts: int = 3,
    ) -> tuple[int, dict[str, Any], str]:
        last: tuple[int, dict[str, Any], str] = (1, {}, "")
        for attempt in range(attempts):
            try:
                rc, payload, raw = self._run_json(cmd, timeout=timeout)
            except subprocess.TimeoutExpired:
                logger.warning("即梦 CLI 超时，准备重试 %s/%s", attempt + 1, attempts)
                if attempt + 1 == attempts:
                    raise
                time.sleep(2)
                continue
            last = (rc, payload, raw)
            if rc == 0 and payload.get("ok"):
                return last
            if attempt + 1 == attempts or not self._is_transient_cli_failure(rc, payload, raw):
                return last
            logger.warning("即梦 CLI 暂时失败，准备重试 %s/%s，exit=%s", attempt + 1, attempts, rc)
            time.sleep(1.5 * (attempt + 1))
        return last

    def _wait_and_download(
        self,
        bin_path: str,
        project_id: str,
        submit_id: str,
        out_path: Path,
        is_video: bool,
        on_stage,
    ) -> None:
        on_stage("rendering")
        wait_timeout = "15m" if is_video else "10m"
        interval = "4s" if is_video else "3s"
        logger.info("dreamina-canvas operation wait submit_id=%s project_id=%s", submit_id, project_id)

        rc, wait_payload, wait_raw = self._run_json_retry(
            [
                bin_path,
                "operation",
                "wait",
                submit_id,
                "--project-id",
                project_id,
                "--timeout",
                wait_timeout,
                "--interval",
                interval,
                "--non-interactive",
                "--format",
                "json",
            ],
            timeout=980 if is_video else 680,
            attempts=2,
        )
        if rc != 0 or not wait_payload.get("ok"):
            raise RuntimeError(
                f"即梦生成等待失败：{self._format_cli_error(rc, wait_payload, wait_raw, is_video=is_video)}"
            )

        wait_data = wait_payload.get("data") or {}
        sub_err = wait_data.get("submissionError")
        if isinstance(sub_err, dict) and sub_err.get("message"):
            diags = sub_err.get("diagnostics") or []
            detail = "；".join(str(d.get("detail", "")) for d in diags if isinstance(d, dict) and d.get("detail"))
            raise RuntimeError(f"即梦生成任务失败：{sub_err.get('message')} {detail}".strip())

        resources = wait_data.get("resources") if isinstance(wait_data.get("resources"), list) else []
        out_res_id = ""
        failed_msg = ""
        for res in resources:
            if not isinstance(res, dict):
                continue
            r_state = str(res.get("state") or "").upper()
            r_id = str(res.get("resourceId") or "").strip()
            if r_state == "FAILED":
                failed_msg = str(res.get("message") or "资源生成失败")
                continue
            if r_id:
                out_res_id = r_id
                break

        if not out_res_id:
            raise RuntimeError(f"即梦生成未产出可用资源：{failed_msg or wait_raw[:300]}")

        on_stage("saving")
        suffix = ".mp4" if is_video else ".img"
        saved = False
        last_err = "下载即梦生成结果失败"
        for attempt in range(4):
            dl_tmp = out_path.parent / f"_dreamina_dl_{uuid.uuid4().hex[:8]}{suffix}"
            try:
                rc, dl_payload, dl_raw = self._run_json(
                    [
                        bin_path,
                        "resource",
                        "download",
                        out_res_id,
                        "--project-id",
                        project_id,
                        "--output",
                        str(dl_tmp),
                        "--non-interactive",
                        "--format",
                        "json",
                    ],
                    timeout=300 if is_video else 180,
                )
                if rc == 0 and dl_payload.get("ok") and dl_tmp.is_file() and dl_tmp.stat().st_size > 0:
                    if is_video:
                        out_path.parent.mkdir(parents=True, exist_ok=True)
                        dl_tmp.replace(out_path)
                    else:
                        with Image.open(dl_tmp) as gen_img:
                            _save_result_photo(gen_img, out_path)
                    saved = True
                    break
                last_err = self._format_cli_error(rc, dl_payload, dl_raw)
                if attempt == 3 or not self._is_transient_cli_failure(rc, dl_payload, dl_raw):
                    break
                logger.warning("即梦结果下载失败，准备重试 %s/4：%s", attempt + 1, last_err)
                time.sleep(2 * (attempt + 1))
            finally:
                dl_tmp.unlink(missing_ok=True)
        if not saved:
            raise RuntimeError(f"下载即梦生成结果失败：{last_err}")

    def transform(self, image_bytes: bytes, style: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        bin_path = self._require_bin()
        project_id = self._ensure_project_id(bin_path)
        prompt = _build_style_prompt(style, subject)
        title = str(style.get("name_zh") or style.get("name") or style.get("id") or "风格照片")[:40]

        jpg_bytes, w, h = _prepare_jpeg_with_size(image_bytes, max_side=2048, quality=92)
        ratio = _nearest_canvas_ratio(w, h)
        tmp_in = out_path.parent / f"_dreamina_in_{uuid.uuid4().hex[:8]}.jpg"
        tmp_in.write_bytes(jpg_bytes)

        try:
            ref_id = self._upload_reference(bin_path, project_id, tmp_in)
            logger.info(
                "dreamina-canvas i2i model=%s res=%s ratio=%s ref=%s",
                self.image_model,
                self.image_resolution,
                ratio,
                ref_id,
            )
            cmd = [
                bin_path,
                "node",
                "create",
                "image",
                "--project-id",
                project_id,
                "--mode",
                "i2i",
                "--model",
                self.image_model,
                "--ratio",
                ratio,
                "--resolution",
                self.image_resolution,
                "--count",
                "1",
                "--ref",
                f"res:{ref_id}",
                "--prompt",
                prompt,
                "--title",
                title,
                "--credit-ceiling",
                str(self.image_credit_ceiling),
                "--run",
                "--non-interactive",
                "--format",
                "json",
            ]
            rc, payload, raw = self._run_json(cmd, timeout=90)
            if rc != 0 or not payload.get("ok"):
                raise RuntimeError(
                    self._format_cli_error(
                        rc,
                        payload,
                        raw,
                        ceiling=self.image_credit_ceiling,
                        is_video=False,
                    )
                )

            submission = (payload.get("data") or {}).get("submission") or {}
            submit_id = str(submission.get("submitId") or "").strip()
            if not submit_id:
                raise RuntimeError(f"即梦生图任务未返回 submitId：{payload!r}")

            self._wait_and_download(bin_path, project_id, submit_id, out_path, is_video=False, on_stage=on_stage)
        finally:
            tmp_in.unlink(missing_ok=True)

    def transform_video(self, image_bytes: bytes, template: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        bin_path = self._require_bin()
        project_id = self._ensure_project_id(bin_path)
        prompt = _build_video_prompt(template, subject)
        duration = min(15, max(4, int(self.video_duration or template.get("duration") or 15)))
        title = str(template.get("name_zh") or template.get("name") or template.get("id") or "动态视频")[:40]

        jpg_bytes, w, h = _prepare_jpeg_with_size(image_bytes, max_side=1280, quality=90)
        ratio = _nearest_canvas_ratio(w, h)
        tmp_in = out_path.parent / f"_dreamina_vin_{uuid.uuid4().hex[:8]}.jpg"
        tmp_in.write_bytes(jpg_bytes)

        try:
            ref_id = self._upload_reference(bin_path, project_id, tmp_in)
            motion_id = self._motion_reference_id(bin_path, project_id, str(template.get("id") or ""))
            logger.info(
                "dreamina-canvas video model=%s res=%s dur=%ss ratio=%s ref=%s motion=%s",
                self.video_model,
                self.video_resolution,
                duration,
                ratio,
                ref_id,
                motion_id or "-",
            )
            cmd = [
                bin_path,
                "node",
                "create",
                "video",
                "--project-id",
                project_id,
                "--mode",
                "m2v",
                "--model",
                self.video_model,
                "--ratio",
                ratio,
                "--resolution",
                self.video_resolution,
                "--duration",
                str(duration),
                "--count",
                "1",
                "--ref",
                f"res:{ref_id}",
            ]
            if motion_id:
                cmd.extend(["--ref", f"res:{motion_id}"])
            cmd.extend([
                "--prompt",
                prompt,
                "--title",
                title,
                "--credit-ceiling",
                str(self.video_credit_ceiling),
                "--run",
                "--non-interactive",
                "--format",
                "json",
            ])
            rc, payload, raw = self._run_json(cmd, timeout=90)
            if rc != 0 or not payload.get("ok"):
                raise RuntimeError(
                    self._format_cli_error(
                        rc,
                        payload,
                        raw,
                        ceiling=self.video_credit_ceiling,
                        is_video=True,
                    )
                )

            submission = (payload.get("data") or {}).get("submission") or {}
            submit_id = str(submission.get("submitId") or "").strip()
            if not submit_id:
                raise RuntimeError(f"即梦生视频任务未返回 submitId：{payload!r}")

            self._wait_and_download(bin_path, project_id, submit_id, out_path, is_video=True, on_stage=on_stage)
        finally:
            tmp_in.unlink(missing_ok=True)


# =============================================================================
# 3. 本机 ComfyUI · Qwen-Image-2.1 GGUF 图生图
# =============================================================================
class QwenComfyProvider(BaseProvider):
    """通过本机 ComfyUI HTTP API 调用 Qwen-Image-2.1 GGUF 做风格图生图。"""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        workflow_path: Optional[Path] = None,
        steps: int = 20,
        cfg: float = 1.0,
        resolution: int = 1024,
        sampler_name: str = "euler",
        scheduler: str = "simple",
        timeout_sec: int = 900,
        unet_name: str = "qwen-image-2.1-Q6_K.gguf",
        clip_device: str = "default",
        cache_device: str = "gpu",
    ):
        self.base_url = base_url.rstrip("/")
        self.workflow_path = Path(
            workflow_path
            or (Path(__file__).resolve().parent / "workflows" / "qwen_image_21_edit_api.json")
        )
        self.steps = max(1, int(steps))
        self.cfg = float(cfg)
        self.resolution = max(256, int(resolution))
        self.sampler_name = sampler_name or "euler"
        self.scheduler = scheduler or "simple"
        self.timeout_sec = max(60, int(timeout_sec))
        self.unet_name = (unet_name or "qwen-image-2.1-Q6_K.gguf").strip()
        self.clip_device = (clip_device or "default").strip()
        self.cache_device = (cache_device or "gpu").strip()

    def _load_workflow(self) -> dict:
        raw = json.loads(self.workflow_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise RuntimeError(f"Qwen Comfy 工作流格式异常：{self.workflow_path}")
        return raw

    def _upload_image(self, image_bytes: bytes, filename: str) -> str:
        import httpx

        # 参考图必须保留脸部细节；生成分辨率可以更低，但上传不能压到 480/512
        jpeg = _prepare_jpeg_bytes(image_bytes, max_side=1536, quality=95)
        files = {"image": (filename, jpeg, "image/jpeg")}
        data = {"overwrite": "true"}
        with httpx.Client(timeout=60.0) as client:
            r = client.post(f"{self.base_url}/upload/image", files=files, data=data)
            r.raise_for_status()
            payload = r.json()
        name = payload.get("name") or filename
        subfolder = payload.get("subfolder") or ""
        return f"{subfolder}/{name}".lstrip("/") if subfolder else name

    def _queue_prompt(self, workflow: dict, client_id: str) -> str:
        import httpx

        body = {"prompt": workflow, "client_id": client_id}
        with httpx.Client(timeout=60.0) as client:
            r = client.post(f"{self.base_url}/prompt", json=body)
            if r.status_code >= 400:
                detail = r.text[:500]
                raise RuntimeError(f"ComfyUI 提交失败 HTTP {r.status_code}: {detail}")
            payload = r.json()
        prompt_id = payload.get("prompt_id")
        if not prompt_id:
            raise RuntimeError(f"ComfyUI 未返回 prompt_id：{payload!r}")
        node_errors = payload.get("node_errors") or {}
        if node_errors:
            raise RuntimeError(f"ComfyUI 工作流节点错误：{node_errors}")
        return str(prompt_id)

    def _ws_url(self) -> str:
        return self.base_url.replace("https://", "wss://").replace("http://", "ws://") + "/ws"

    def _open_progress_ws(self, client_id: str):
        try:
            import websocket as ws_lib
        except ImportError:
            logger.warning("未安装 websocket-client，无法推送采样步数")
            return None
        try:
            ws = ws_lib.create_connection(
                f"{self._ws_url()}?clientId={client_id}",
                timeout=8,
            )
            ws.settimeout(0.8)
            return ws
        except Exception as exc:
            logger.warning("ComfyUI WebSocket 不可用，将仅轮询历史：%s", exc)
            return None

    def _wait_history(self, prompt_id: str, *, ws=None, on_stage=_ignore_stage) -> dict:
        import httpx

        deadline = time.time() + self.timeout_sec
        last_step = -1
        try:
            with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
                while time.time() < deadline:
                    if ws is not None:
                        try:
                            while True:
                                raw = ws.recv()
                                if isinstance(raw, (bytes, bytearray)):
                                    continue
                                msg = json.loads(raw)
                                if msg.get("type") != "progress":
                                    continue
                                data = msg.get("data") or {}
                                if data.get("prompt_id") and str(data.get("prompt_id")) != str(prompt_id):
                                    continue
                                value = int(data.get("value") or 0)
                                max_v = int(data.get("max") or 0)
                                if max_v <= 0 or value == last_step:
                                    continue
                                last_step = value
                                on_stage({"stage": "rendering", "step": value, "steps": max_v})
                        except Exception:
                            # recv 超时或瞬时断流：继续轮询 history
                            pass

                    try:
                        r = client.get(f"{self.base_url}/history/{prompt_id}")
                        r.raise_for_status()
                        hist = r.json() or {}
                    except Exception as exc:
                        logger.warning("poll ComfyUI history failed: %s", exc)
                        time.sleep(1.0)
                        continue

                    entry = hist.get(prompt_id)
                    if entry:
                        msgs = (entry.get("status") or {}).get("messages") or []
                        err = next((m for m in msgs if isinstance(m, list) and m and m[0] == "execution_error"), None)
                        if err:
                            detail = err[1] if len(err) > 1 else err
                            if isinstance(detail, dict):
                                detail = detail.get("exception_message") or detail
                            raise RuntimeError(f"ComfyUI 执行失败：{detail}")
                        outputs = entry.get("outputs") or {}
                        status = (entry.get("status") or {}).get("status_str")
                        if outputs or status == "success":
                            return entry
                        if status == "error":
                            raise RuntimeError(f"ComfyUI 执行失败：status=error prompt_id={prompt_id}")
                    time.sleep(0.6)
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
        raise TimeoutError(f"等待 ComfyUI 完成超时（{self.timeout_sec}s），prompt_id={prompt_id}")

    def _download_output(self, history_entry: dict, out_path: Path) -> None:
        import httpx

        outputs = history_entry.get("outputs") or {}
        image_meta = None
        for node_out in outputs.values():
            images = node_out.get("images") or []
            if images:
                image_meta = images[0]
                break
        if not image_meta:
            raise RuntimeError(f"ComfyUI 历史无输出图片：{outputs!r}")

        params = {
            "filename": image_meta["filename"],
            "subfolder": image_meta.get("subfolder") or "",
            "type": image_meta.get("type") or "output",
        }
        with httpx.Client(timeout=120.0) as client:
            r = client.get(f"{self.base_url}/view", params=params)
            r.raise_for_status()
            raw = r.content
        with Image.open(io.BytesIO(raw)) as image:
            _save_result_photo(image, out_path)

    def transform(self, image_bytes: bytes, style: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        import httpx

        prompt = _build_qwen_edit_prompt(style, subject)
        logger.info(
            "qwen comfy url=%s unet=%s steps=%s cfg=%s res=%s prompt=%r",
            self.base_url,
            self.unet_name,
            self.steps,
            self.cfg,
            self.resolution,
            prompt[:160],
        )

        on_stage("rendering")
        try:
            with httpx.Client(timeout=5.0) as client:
                client.get(f"{self.base_url}/system_stats").raise_for_status()
        except Exception as exc:
            raise RuntimeError(
                f"无法连接本机 ComfyUI（{self.base_url}）。请先运行 tools/start_comfyui_qwen.command：{exc}"
            ) from exc

        upload_name = f"aigc_{uuid.uuid4().hex[:12]}.jpg"
        stored_name = self._upload_image(image_bytes, upload_name)

        workflow = self._load_workflow()
        # UnetLoaderGGUF
        workflow["1"]["inputs"]["unet_name"] = self.unet_name
        # CLIPLoader：文本编码器设备（本机版本仅支持 default / cpu，default 即优先 GPU）
        workflow["2"]["inputs"]["device"] = self.clip_device
        # QwenImage21Cache：缓存设备（auto / gpu / cpu / off）
        workflow["6"]["inputs"]["device"] = self.cache_device
        # LoadImage
        workflow["4"]["inputs"]["image"] = stored_name
        # TextEncodeQwenImage21：Autogrow 必须用点号键 images.image_1
        # 嵌套 {"images":{"image_1":[...]}} 会被 Comfy 静默丢弃 → 变成无参考文生图（换脸/换性别）
        te_inputs = workflow["5"]["inputs"]
        te_inputs.pop("images", None)
        for k in list(te_inputs):
            if k.startswith("images."):
                te_inputs.pop(k, None)
        te_inputs["prompt"] = prompt
        te_inputs["negative_prompt"] = _QWEN_NEGATIVE
        te_inputs["resolution"] = self.resolution
        te_inputs["images.image_1"] = ["4", 0]
        # KSampler：CFG 默认 1.0；>1 时文字更容易盖过参考图
        workflow["7"]["inputs"]["seed"] = int(uuid.uuid4().int % (2**31 - 1))
        workflow["7"]["inputs"]["steps"] = self.steps
        workflow["7"]["inputs"]["cfg"] = self.cfg
        workflow["7"]["inputs"]["sampler_name"] = self.sampler_name
        workflow["7"]["inputs"]["scheduler"] = self.scheduler

        client_id = uuid.uuid4().hex
        # 先连 WS，再提交任务，避免漏掉早期 progress
        progress_ws = self._open_progress_ws(client_id)
        prompt_id = self._queue_prompt(workflow, client_id)
        history = self._wait_history(prompt_id, ws=progress_ws, on_stage=on_stage)

        on_stage("saving")
        self._download_output(history, out_path)


# =============================================================================
# 4. 本地演示模式（MockProvider & MockVideoProvider）
# =============================================================================
class MockProvider(BaseProvider):
    """用 Pillow 滤镜模拟风格化，仅用于演示产品流程，非真实 AI 生成。"""

    def transform(self, image_bytes: bytes, style: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        on_stage("rendering")
        img = _style_filter(img, style.get("id", ""))
        _draw_demo_badge(img)
        on_stage("saving")
        _save_result_photo(img, out_path)


class MockVideoProvider(BaseVideoProvider):
    """用 Pillow + FFmpeg 合成 3 秒平滑推镜特效 MP4，用于本地无密钥演示完整视频流程。"""

    def transform_video(self, image_bytes: bytes, template: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("当前为演示模式，但本机未检测到 ffmpeg，无法合成演示 MP4 视频")

        src = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        src.thumbnail((960, 960), Image.Resampling.LANCZOS)
        w = max(2, (src.width // 2) * 2)
        h = max(2, (src.height // 2) * 2)
        src = src.resize((w, h), Image.Resampling.LANCZOS)

        category = template.get("category", "cinema")
        tpl_name = template.get("name_zh") or template.get("name") or template.get("id", "Video")
        fps = 15
        total_frames = 45  # 3.0s

        cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_path),
        ]

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        on_stage("rendering")
        assert proc.stdin is not None
        try:
            for idx in range(total_frames):
                t = idx / max(1, total_frames - 1)
                zoom = 1.0 + 0.14 * t
                cw = w / zoom
                ch = h / zoom
                left = (w - cw) / 2.0
                top = (h - ch) / 2.0
                frame = src.transform(
                    (w, h),
                    Image.Transform.EXTENT,
                    (left, top, left + cw, top + ch),
                    Image.Resampling.BILINEAR,
                )
                if category == "vibe":
                    frame = ImageEnhance.Color(_matrix(frame, TEAL_MAGENTA)).enhance(1.0 + 0.25 * t)
                elif category == "magic":
                    frame = ImageEnhance.Contrast(frame).enhance(1.05 + 0.18 * t)
                elif category == "interact":
                    frame = ImageEnhance.Brightness(frame).enhance(1.0 + 0.08 * t)
                else:
                    frame = _matrix(frame, WARM)

                _draw_demo_badge(frame, label=f"DEMO VIDEO · {tpl_name}")
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
            proc.stdin = None

        on_stage("saving")
        _, stderr_bytes = proc.communicate(timeout=30)
        if proc.returncode != 0:
            err_text = stderr_bytes.decode("utf-8", errors="replace")[-300:]
            raise RuntimeError(f"演示视频合成失败：{err_text}")


def _draw_demo_badge(img: Image.Image, label: str = "AIGC Experience DEMO") -> None:
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=24)
    except TypeError:  # Pillow < 10.1
        font = ImageFont.load_default()
    box = draw.textbbox((0, 0), label, font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    x, y = max(12, img.width - w - 18), max(12, img.height - h - 18)
    draw.rounded_rectangle([x - 10, y - 8, x + w + 10, y + h + 8], radius=8, fill=(0, 0, 0, 190))
    draw.text((x, y), label, font=font, fill=(255, 255, 255))


def _matrix(img: Image.Image, matrix: list) -> Image.Image:
    return img.convert("RGB", matrix)


def _style_filter(img: Image.Image, style_id: str) -> Image.Image:
    sid = style_id or ""
    if sid == "pixel":
        small = img.resize((max(8, img.width // 12), max(8, img.height // 12)), Image.Resampling.NEAREST)
        return small.resize(img.size, Image.Resampling.NEAREST)
    if sid == "sketch":
        gray = ImageOps.grayscale(img)
        edges = ImageOps.invert(gray.filter(ImageFilter.FIND_EDGES))
        return ImageOps.autocontrast(edges).convert("RGB")
    if sid == "manga":
        gray = ImageOps.grayscale(img).filter(ImageFilter.SMOOTH_MORE)
        return ImageOps.posterize(gray, 4).convert("RGB")
    if sid == "goldstatue":
        return ImageOps.posterize(_matrix(img, SEPIA), 5)
    if sid == "oil":
        return ImageOps.posterize(_matrix(img, SEPIA), 6)
    if sid in ("anime", "ghibli"):
        return ImageEnhance.Color(ImageOps.posterize(img, 5)).enhance(1.6).filter(ImageFilter.SMOOTH)
    if sid == "cyberpunk":
        return ImageEnhance.Contrast(_matrix(img, TEAL_MAGENTA)).enhance(1.3)
    if sid in ("clay", "toy", "lego", "chibi", "3drender", "pixar", "robot", "mecha", "cat", "doll", "guofeng", "hanfu"):
        return img.quantize(colors=32).convert("RGB").filter(ImageFilter.SHARPEN)
    if sid == "watercolor":
        return ImageEnhance.Brightness(img.filter(ImageFilter.GaussianBlur(1.5))).enhance(1.05)
    if sid == "inkwash":
        return _matrix(ImageOps.autocontrast(img), WARM)
    return img.filter(ImageFilter.SMOOTH)


SEPIA = [0.393, 0.769, 0.189, 0, 0.349, 0.686, 0.168, 0, 0.272, 0.534, 0.131, 0]
TEAL_MAGENTA = [0.95, 0.0, 0.25, 0, 0.0, 1.0, 0.0, 0, 0.25, 0.0, 1.1, 0]
WARM = [1.05, 0.08, 0.04, 0, 0.0, 0.98, 0.05, 0, 0.0, 0.0, 0.92, 0]


# =============================================================================
# 5. 本机 ComfyUI · Wan 2.2 TI2V-5B（图生视频）
# =============================================================================
class WanComfyProvider(QwenComfyProvider, BaseVideoProvider):
    """通过本机 ComfyUI 原生 Wan 2.2 节点做图生视频。"""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        workflow_path: Optional[Path] = None,
        steps: int = 10,
        cfg: float = 5.0,
        sampler_name: str = "uni_pc",
        scheduler: str = "simple",
        shift: float = 8.0,
        fps: int = 24,
        width: int = 704,
        height: int = 1280,
        length: int = 121,
        timeout_sec: int = 1800,
        unet_name: str = "wan2.2_ti2v_5B_fp16.safetensors",
        clip_name: str = "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        vae_name: str = "wan2.2_vae.safetensors",
    ):
        BaseVideoProvider.__init__(self)
        self.base_url = base_url.rstrip("/")
        self.workflow_path = Path(
            workflow_path
            or (Path(__file__).resolve().parent / "workflows" / "wan22_i2v_api.json")
        )
        self.steps = max(1, int(steps))
        self.cfg = float(cfg)
        self.sampler_name = sampler_name or "uni_pc"
        self.scheduler = scheduler or "simple"
        self.shift = float(shift)
        self.fps = max(1, int(fps))
        self.width = max(64, int(width) // 16 * 16)
        self.height = max(64, int(height) // 16 * 16)
        self.length = max(1, int(length))
        self.timeout_sec = max(60, int(timeout_sec))
        self.unet_name = unet_name.strip()
        self.clip_name = clip_name.strip()
        self.vae_name = vae_name.strip()

    def _download_output(self, history_entry: dict, out_path: Path) -> None:
        import httpx

        outputs = history_entry.get("outputs") or {}
        meta = None
        for node_out in outputs.values():
            for key in ("videos", "gifs", "images"):
                items = node_out.get(key) or []
                if items:
                    meta = items[0]
                    break
            if meta:
                break
        if not meta:
            raise RuntimeError(f"ComfyUI 历史无输出视频：{outputs!r}")

        params = {
            "filename": meta["filename"],
            "subfolder": meta.get("subfolder") or "",
            "type": meta.get("type") or "output",
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with httpx.Client(timeout=300.0) as client:
            r = client.get(f"{self.base_url}/view", params=params)
            r.raise_for_status()
            out_path.write_bytes(r.content)

    def transform_video(self, image_bytes: bytes, template: dict, subject: str, out_path: Path, *, on_stage=_ignore_stage) -> None:
        import httpx

        prompt = _build_wan_prompt(template, subject)
        logger.info(
            "wan comfy url=%s unet=%s steps=%s cfg=%s %dx%d len=%d prompt=%r",
            self.base_url, self.unet_name, self.steps, self.cfg,
            self.width, self.height, self.length, prompt[:160],
        )
        try:
            with httpx.Client(timeout=10.0) as client:
                client.get(f"{self.base_url}/system_stats").raise_for_status()
        except Exception as exc:
            raise RuntimeError(
                f"无法连接本机 ComfyUI（{self.base_url}）。请先启动 ComfyUI：{exc}"
            ) from exc

        upload_name = f"aigc_{uuid.uuid4().hex[:12]}.jpg"
        stored_name = self._upload_image(image_bytes, upload_name)

        workflow = self._load_workflow()
        workflow["37"]["inputs"]["unet_name"] = self.unet_name
        workflow["38"]["inputs"]["clip_name"] = self.clip_name
        workflow["39"]["inputs"]["vae_name"] = self.vae_name
        workflow["4"]["inputs"]["image"] = stored_name
        workflow["48"]["inputs"]["shift"] = self.shift
        latent = workflow["55"]["inputs"]
        # 按输入图片的宽高比自动匹配分辨率（保持宽或高为基准，取 16 的倍数），
        # 避免把人物强行拉伸到固定的 704x1280 而变形。
        width, height = _fit_wan_size(image_bytes, self.width, self.height)
        latent["width"] = width
        latent["height"] = height
        latent["length"] = self.length
        workflow["6"]["inputs"]["text"] = prompt
        workflow["7"]["inputs"]["text"] = _build_wan_negative(template)
        ks = workflow["3"]["inputs"]
        ks["seed"] = int(uuid.uuid4().int % (2**31 - 1))
        ks["steps"] = self.steps
        ks["cfg"] = self.cfg
        ks["sampler_name"] = self.sampler_name
        ks["scheduler"] = self.scheduler
        workflow["10"]["inputs"]["fps"] = self.fps

        on_stage("rendering")
        client_id = uuid.uuid4().hex
        progress_ws = self._open_progress_ws(client_id)
        prompt_id = self._queue_prompt(workflow, client_id)
        history = self._wait_history(prompt_id, ws=progress_ws, on_stage=on_stage)

        on_stage("saving")
        self._download_output(history, out_path)
