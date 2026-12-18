#!/usr/bin/env python3
"""Download Qwen-Image-2.1 GGUF + encoder + VAE into aigc-experience/models/qwen-image-2.1/."""
from __future__ import annotations

from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parent.parent / "models" / "qwen-image-2.1"

JOBS = [
    # 默认用 Q6_K（更高量化，画质更好；显存/内存紧可退回 Q5_K_M / Q4_K_M）
    ("unsloth/Qwen-Image-2.1-GGUF", "qwen-image-2.1-Q6_K.gguf", ROOT / "unet"),
    ("unsloth/Qwen-Image-2.1-GGUF", "qwen-image-2.1-Q5_K_M.gguf", ROOT / "unet"),
    ("unsloth/Qwen-Image-2.1-GGUF", "qwen-image-2.1-Q4_K_M.gguf", ROOT / "unet"),
    ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", ROOT / "text_encoders"),
    ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", ROOT / "vae"),
]


def main() -> None:
    for repo, filename, dest in JOBS:
        dest.mkdir(parents=True, exist_ok=True)
        print(f"START {repo} {filename}", flush=True)
        path = hf_hub_download(repo_id=repo, filename=filename, local_dir=str(dest))
        print(f"DONE {path}", flush=True)
    print("ALL_DONE", flush=True)


if __name__ == "__main__":
    main()
