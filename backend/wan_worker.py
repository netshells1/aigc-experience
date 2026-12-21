"""One offline Wan2.2 TI2V 5B job. Run via wan_local with the dedicated Python environment."""
import gc
import io
import json
import math
import mmap
import os
import secrets
import subprocess
import sys
import time
import warnings
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")

import torch
from accelerate import cpu_offload, init_empty_weights
from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanImageToVideoPipeline, WanTransformer3DModel
from PIL import Image, ImageOps
from safetensors.torch import save_file
from transformers import T5TokenizerFast, UMT5Config, UMT5EncoderModel

MODEL = Path("model")
FPS = 24
STEPS = 22
NEGATIVE = ("静止不动，静态照片，画面闪烁，人物变脸，扭曲，过曝，细节模糊，字幕，文字，水印，"
            "低质量，压缩噪点，多余的手指，手部畸形，五官畸形，多余肢体，镜头抖动，快速切换场景")


def report(message):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


def read_weights(module, folder):
    # Writable mmap would exceed the Windows commit limit. Keep the CPU views
    # read-only for the entire job, including blocks streamed by Accelerate.
    weights = {}
    expected = module.state_dict()
    for path in sorted(folder.glob("*.safetensors")):
        with path.open("rb") as f:
            source = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            size = int.from_bytes(source[:8], "little")
            if not 2 <= size <= min(100_000_000, len(source) - 8):
                raise ValueError(f"Invalid header in {path}")
            entries = json.loads(source[8:8+size])
            entries.pop("__metadata__", None)
            cursor = 0
            for key, spec in sorted(entries.items(), key=lambda pair: pair[1]["data_offsets"][0]):
                start, end = spec["data_offsets"]
                shape = spec["shape"]
                src_dtype = {"F32": torch.float32, "BF16": torch.bfloat16}[spec["dtype"]]
                n = math.prod(shape)
                if (key in weights or key not in expected or tuple(shape) != expected[key].shape
                        or start != cursor or end + 8 + size > len(source) or n < 1
                        or end - start != n * src_dtype.itemsize):
                    raise ValueError(f"Invalid checkpoint tensor {key}")
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore", message="The given buffer is not writable.*")
                    weights[key] = torch.frombuffer(
                        source, dtype=src_dtype, count=n, offset=8+size+start
                    ).view(shape)
                cursor = end
            if cursor + 8 + size != len(source):
                raise ValueError(f"Incomplete shard {path}")
    return weights


def transformer_weights(module):
    # Cache the conversion once. Recasting offloaded blocks on every denoising
    # step would require reading the full 20 GB FP32 checkpoint over and over.
    cache = Path("wan22-bf16")
    if not cache.exists():
        report("Preparing BF16 blocks")
        staging = cache.with_suffix(".tmp")
        staging.mkdir(exist_ok=True)
        weights = read_weights(module, MODEL / "transformer")
        for i in range(len(module.blocks) + 1):
            prefix = f"blocks.{i}."
            group = {}
            for key in list(weights):
                if key.startswith(prefix) or i == len(module.blocks):
                    full = any(p in module._keep_in_fp32_modules for p in key.split("."))
                    group[key] = weights.pop(key).to(torch.float32 if full else torch.bfloat16)
            save_file(group, staging / f"part-{i:02}.safetensors")
        staging.rename(cache)
    return read_weights(module, cache)


def load_weights(module, folder):
    gpu = torch.device("cuda:0")
    weights = transformer_weights(module) if folder == "transformer" else read_weights(module, MODEL / folder)
    if folder == "text_encoder":
        weights["encoder.embed_tokens.weight"] = weights["shared.weight"]
    module.load_state_dict(weights, strict=True, assign=True)
    module.eval().requires_grad_(False)
    if folder == "text_encoder":
        return cpu_offload(module, execution_device=gpu)
    if folder == "vae":
        # Only the first frame needs encoding. Leave the decoder mapped on
        # disk until the transformer has been released.
        module.encoder.to(device=gpu, dtype=torch.bfloat16)
        module.quant_conv.to(device=gpu, dtype=torch.bfloat16)
        return module
    for name, child in module.named_children():
        if name != "blocks":
            child.to(gpu)
    module.scale_shift_table = torch.nn.Parameter(module.scale_shift_table.to(gpu), requires_grad=False)
    for i, block in enumerate(module.blocks):
        if i < 3:
            block.to(gpu)
        else:
            cpu_offload(block, execution_device=gpu)
    return module


def prepare_photo(data):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP", "GIF"]) as img:
        if img.width * img.height > 24_000_000:
            raise ValueError("Image exceeds 24 megapixels")
        photo = ImageOps.exif_transpose(img).convert("RGB")
    # Wan patchification requires multiples of 32. Preserve the input framing.
    sizes = [(320, 576), (384, 512), (448, 448), (512, 384), (576, 320)]
    size = min(sizes, key=lambda s: abs(s[0]/s[1] - photo.width/photo.height))
    return ImageOps.fit(photo, size, Image.Resampling.LANCZOS)


@torch.inference_mode()
def render(photo, prompt, frames, seed):
    torch.set_num_threads(4)
    report(f"GPU {torch.cuda.get_device_name()} free={torch.cuda.mem_get_info()[0]/2**30:.1f} GiB")
    with init_empty_weights():
        encoder = UMT5EncoderModel(UMT5Config.from_pretrained(MODEL / "text_encoder"))
        vae = AutoencoderKLWan.from_config(AutoencoderKLWan.load_config(MODEL / "vae"))
        transformer = WanTransformer3DModel.from_config(WanTransformer3DModel.load_config(MODEL / "transformer"))
    pipe = WanImageToVideoPipeline(
        tokenizer=T5TokenizerFast.from_pretrained(MODEL / "tokenizer", local_files_only=True),
        text_encoder=load_weights(encoder, "text_encoder"),
        vae=vae, transformer=transformer, expand_timesteps=True,
        scheduler=UniPCMultistepScheduler.from_pretrained(MODEL / "scheduler", local_files_only=True),
    )
    report("Encoding prompt")
    positive, negative = pipe.encode_prompt(prompt, negative_prompt=NEGATIVE, device=torch.device("cuda"),
                                            max_sequence_length=512)
    pipe.text_encoder = None
    del encoder
    gc.collect()
    torch.cuda.empty_cache()
    report("Loading Wan transformer and VAE")
    load_weights(vae, "vae")
    load_weights(transformer, "transformer")
    report(f"Denoising {photo.size} x {frames}, steps={STEPS}, seed={seed}")
    latents = pipe(
        image=photo, prompt_embeds=positive, negative_prompt_embeds=negative,
        height=photo.height, width=photo.width, num_frames=frames,
        num_inference_steps=STEPS, guidance_scale=5.0,
        generator=torch.Generator(device="cuda").manual_seed(seed), output_type="latent",
    ).frames
    # Release the 5B denoiser before reconstructing full frames.
    del transformer, pipe
    gc.collect()
    torch.cuda.empty_cache()
    report("Decoding")
    vae.encoder.to("meta")
    vae.quant_conv.to("meta")
    vae.post_quant_conv.to(device="cuda", dtype=torch.bfloat16)
    vae.decoder.to(device="cuda", dtype=torch.bfloat16)
    mean = latents.new_tensor(vae.config.latents_mean).view(1, -1, 1, 1, 1)
    std = latents.new_tensor(vae.config.latents_std).view(1, -1, 1, 1, 1)
    video = vae.decode((latents * std + mean).to(vae.dtype)).sample[0]
    if not torch.isfinite(video).all():
        raise RuntimeError("Invalid Wan output")
    return ((video.permute(1, 2, 3, 0) + 1) * 127.5).round().byte().cpu().numpy()


def main():
    params = json.loads(sys.stdin.buffer.readline())
    photo = prepare_photo(sys.stdin.buffer.read())
    count = FPS * params["duration"]
    # Wan produces 4n+1 frames. Remove the last frame to export exactly five seconds.
    frames = render(photo, params["prompt"], count + 1, secrets.randbits(31))
    if len(frames) != count + 1:
        raise RuntimeError("Unexpected frame count")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{photo.width}x{photo.height}", "-r", str(FPS), "-i", "pipe:0",
        "-an", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-f", "mp4", sys.argv[1],
    ], input=frames[:count].tobytes(), check=True)
    report(f"Finished, peak={torch.cuda.max_memory_allocated()/2**30:.2f} GiB")


if __name__ == "__main__":
    main()
