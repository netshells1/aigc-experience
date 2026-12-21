"""Run one local Wan job at a time without loading CUDA in the web process."""
import json
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from .providers import BaseVideoProvider, _ignore_stage
from .qwen_local import _release_qwen

logger = logging.getLogger(__name__)


class LocalWanProvider(BaseVideoProvider):
    model = "Wan2.2-TI2V-5B"
    duration = 5

    def __init__(self, directory: str, *, release_qwen=False):
        self.directory = Path(directory).resolve() if directory else None
        self.release_qwen = release_qwen

    def transform_video(self, image_bytes, template, subject, out_path, *, on_stage=_ignore_stage):
        folder = self.directory
        if not folder or not (folder / "model/model_index.json").is_file():
            raise RuntimeError("请检查 WAN_LOCAL_DIR 和本地万相模型文件")
        python = folder / "runtime/Scripts/python.exe"
        if not python.is_file() or not shutil.which("ffmpeg"):
            raise RuntimeError("请检查万相独立运行环境和 FFmpeg")
        if self.release_qwen:
            _release_qwen()
        # Wan conditions on frame one. Do not use Dreamina's 15s motion-reference instructions.
        who = subject if subject and subject != "this person" else "画面中的人物"
        prompt = template["prompt"].replace("{subject}", who).replace("this person", who)
        header = json.dumps({"prompt": prompt[:1200], "duration": self.duration}).encode()
        worker = Path(__file__).with_name("wan_worker.py")
        started = time.monotonic()
        with (folder / "wan.log").open("ab") as log:
            result = subprocess.run(
                [str(python), "-I", "-X", "utf8", "-u", str(worker), str(out_path.resolve())],
                cwd=folder, input=header + b"\n" + image_bytes,
                stdout=log, stderr=subprocess.STDOUT, timeout=1800,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if result.returncode or not out_path.is_file() or out_path.stat().st_size < 1024:
            raise RuntimeError(f"本机万相生成失败，请查看 {folder / 'wan.log'}")
        logger.info("Wan local video completed in %.1fs", time.monotonic() - started)
