"""Adapter for the loopback-only Qwen-Image-2.1-Turbo evaluation service."""
import io
import json
import logging
import os
import secrets
import subprocess
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from . import config
from .providers import BaseProvider, _build_style_prompt, _ignore_stage

logger = logging.getLogger(__name__)


def _release_qwen():
    # The photo service is optional and may not have been started yet.
    with httpx.Client(base_url=LocalQwenProvider.url, trust_env=False,
                      follow_redirects=False, timeout=45) as client:
        deadline = time.monotonic() + 360
        while True:
            try:
                health = client.get("/health", timeout=5)
            except httpx.ConnectError:
                return
            health.raise_for_status()
            info = health.json()
            if info.get("model") != LocalQwenProvider.model:
                raise RuntimeError("8012 端口服务不匹配，未发送释放请求")
            if not info.get("busy"):
                if not info.get("loaded"):
                    return
                reply = client.post("/release", headers={"X-Local-Eval": "1"})
                if reply.status_code != 409:
                    reply.raise_for_status()
                    return
            if time.monotonic() >= deadline:
                raise RuntimeError("本机图片任务仍在运行")
            time.sleep(2)


class LocalQwenProvider(BaseProvider):
    model = "Qwen-Image-2.1-Turbo"
    url = "http://127.0.0.1:8012"

    def __init__(self, directory: str, size: str):
        self.directory = Path(directory).resolve() if directory else None
        if size not in {"576x768", "768x1024", "960x1280", "1024x1024"}:
            raise ValueError("不支持的 QWEN_IMAGE_SIZE")
        self.size = size

    def _ensure_service(self, client: httpx.Client) -> None:
        try:
            health = client.get("/health", timeout=5)
        except httpx.ConnectError:
            if not self.directory:
                raise RuntimeError("本机 8012 服务未启动，请配置 QWEN_LOCAL_DIR")
            # Launch the isolated runtime, never import torch into the experience server.
            python = self.directory / "runtime" / "Scripts" / "python.exe"
            subprocess.run(
                [str(python), "-X", "utf8", "launch.py", "--no-browser"],
                cwd=self.directory, check=True, timeout=60,
                env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            health = client.get("/health", timeout=5)
        health.raise_for_status()
        if health.json().get("model") != self.model:
            raise RuntimeError("本机 8012 服务模型不匹配，未发送照片")

    def transform(self, image_bytes, style, subject, out_path, *, on_stage=_ignore_stage):
        prompt = _build_style_prompt(style, subject)
        # The photo picker accepts GIF too. The local engine accepts stills only.
        if image_bytes.startswith(b"GIF8"):
            with Image.open(io.BytesIO(image_bytes)) as photo:
                frame = ImageOps.exif_transpose(photo).convert("RGB")
                frame.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
                buffer = io.BytesIO()
                frame.save(buffer, "PNG")
                image_bytes = buffer.getvalue()
        # Repeatable kiosk presets, while user-written prompts retain random sampling.
        seed = style.get("qwen_seed") if prompt == style.get("qwen_prompt") else None
        if seed is None:
            seed = secrets.randbelow(2**31)
        if style.get("qwen_reference"):
            return self._portrait(image_bytes, style, prompt, seed, out_path)
        form = {"prompt": prompt, "size": self.size, "seed": str(seed)}
        with httpx.Client(base_url=self.url, trust_env=False, follow_redirects=False,
                          timeout=httpx.Timeout(360, connect=5)) as client:
            self._ensure_service(client)
            deadline = time.monotonic() + 180
            while True:
                reply = client.post("/generate", headers={"X-Local-Eval": "1"}, data=form,
                                    files={"image": ("portrait", image_bytes, "application/octet-stream")})
                # Only retry a rejected submission, never resubmit a started job.
                if reply.status_code != 409 or time.monotonic() >= deadline:
                    break
                time.sleep(2)
            reply.raise_for_status()
        with Image.open(io.BytesIO(reply.content), formats=["PNG"]) as result:
            if result.size != tuple(map(int, self.size.split("x"))):
                raise ValueError("本地生成图片尺寸异常")
            # Pickup archives are JPEG. Keep the full resolution of the local result.
            result.convert("RGB").save(out_path, format="JPEG", quality=96, subsampling=0)
        logger.info("Local Qwen finished size=%s total=%ss", self.size, reply.headers.get("X-Total-Seconds"))

    def _portrait(self, image_bytes, style, prompt, seed, out_path):
        style_id = style["id"]
        # The existing 8012 service accepts one file and would silently discard a second.
        folder = self.directory
        if not folder or not (folder / "engine.py").is_file():
            raise RuntimeError("请检查写真生成所需的 QWEN_LOCAL_DIR")
        python = folder / "runtime/Scripts/python.exe"
        reference = config.FRONTEND_DIR / "assets/previews/styles" / f"{style_id}.jpg"
        if not python.is_file() or not reference.is_file():
            raise RuntimeError("本机写真运行环境或参考图不存在")
        _release_qwen()
        worker = Path(__file__).with_name("portrait_worker.py")
        header = json.dumps({"prompt": prompt, "seed": seed, "size": self.size}).encode()
        started = time.monotonic()
        with (folder / "portraits.log").open("ab") as log:
            subprocess.run(
                [str(python), "-I", "-X", "utf8", "-u", str(worker), str(reference), str(out_path.resolve())],
                cwd=folder, input=header + b"\n" + image_bytes, timeout=600, check=True,
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        with Image.open(out_path, formats=["JPEG"]) as image:
            image.verify()
            logger.info("Local portrait %s size=%s time=%.1fs", style_id, image.size, time.monotonic() - started)
