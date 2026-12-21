"""Offline two-image Qwen job, using the local engine's isolated Python runtime."""
import gc
import io
import json
import os
from pathlib import Path
import sys

import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def load_image(source):
    with Image.open(source, formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > 24_000_000 or not 0.35 <= image.width / image.height <= 2.9:
            raise ValueError("照片过大或比例异常")
        return ImageOps.exif_transpose(image).convert("RGBA")


def _pixel_box(image, box):
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("Invalid template region")
    region = (round(x0 * image.width), round(y0 * image.height),
              round(x1 * image.width), round(y1 * image.height))
    if region[0] >= region[2] or region[1] >= region[3]:
        raise ValueError("Empty template region")
    return region


def prepare_reference(image, box, detail_box=None):
    """Use a costume detail for incompatible poses, otherwise suppress the template face."""
    region = _pixel_box(image, box)
    if detail_box is not None:
        left, top, right, bottom = _pixel_box(image, detail_box)
        if left < region[2] and right > region[0] and top < region[3] and bottom > region[1]:
            raise ValueError("Template detail includes face")
        return image.crop((left, top, right, bottom))
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).ellipse(region, fill=255)
    width = region[2] - region[0]
    return Image.composite(image.filter(ImageFilter.GaussianBlur(width * .17)), image,
                           mask.filter(ImageFilter.GaussianBlur(width * .04)))


def load_reference(path):
    # Read the crop when the job starts, just like the server reads the current prompt.
    catalog = Path(__file__).resolve().parents[1] / "styles.yaml"
    styles = yaml.safe_load(catalog.read_text(encoding="utf-8"))["styles"]
    style = next((s for s in styles if s["id"] == path.stem and s.get("qwen_reference")), None)
    if style is None:
        raise ValueError("Unknown portrait reference")
    return prepare_reference(load_image(path), style["qwen_face_box"], style.get("qwen_detail_box"))


def render(engine, reference, portrait, options):
    # The last image is the subject. The first supplies a scene or costume detail.
    width, height = (576, 768) if options["size"] == "576x768" else (768, 1024)
    pipe = engine.load()
    try:
        return engine.render(pipe, options["prompt"], [reference, portrait], width, height, options["seed"])
    except engine.torch.OutOfMemoryError:
        if width == 576:
            raise
        print("双图显存不足，改用 576×768 重新推理")
    # Leave the exception scope before freeing tensors held by the traceback.
    del pipe
    gc.collect()
    engine.torch.cuda.empty_cache()
    return engine.render(engine.load(), options["prompt"], [reference, portrait], 576, 768, options["seed"])


if __name__ == "__main__":
    options = json.loads(sys.stdin.buffer.readline())
    reference = load_reference(Path(sys.argv[1]))
    portrait = load_image(io.BytesIO(sys.stdin.buffer.read()))
    os.environ["QWEN_RESIDENT_BLOCKS"] = "0"
    sys.path.insert(0, str(Path.cwd()))
    import engine

    result, seconds, peak = render(engine, reference, portrait, options)
    result.convert("RGB").save(sys.argv[2], format="JPEG", quality=96, subsampling=0)
    print(f"完成 {result.size} · {seconds}s · {peak} GiB")
