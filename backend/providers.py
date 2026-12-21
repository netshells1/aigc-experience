"""生成 Provider / Generation providers.

图生图（transform）：
  - ArkSeedreamProvider      火山方舟 Seedream（OpenAI 兼容 images.generate）
  - DreaminaCliProvider      即梦官方 dreamina-canvas CLI（消耗即梦账号个人积分）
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
# 3. 本地演示模式（MockProvider & MockVideoProvider）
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
