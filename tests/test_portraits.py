import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from PIL import Image

from backend import config, db, main, portrait_worker
from backend.qwen_local import LocalQwenProvider


class PortraitTests(unittest.TestCase):
    def test_catalog_placement_and_codes(self):
        with patch.object(main, "IMAGE_MODE", "qwen_local"):
            cards = main.list_styles()["styles"]
            self.assertEqual([c["name"] for c in cards[:6]],
                             ["泉州簪花", "敦煌飞天", "苗疆银饰", "冰雪仙境", "东方剑客", "未来机甲"])
            self.assertEqual([c["code"] for c in cards[:6]], [f"{i:03d}" for i in range(25, 31)])
            self.assertEqual([c["code"] for c in cards[6:]], [f"{i:03d}" for i in range(1, 25)])
            self.assertEqual(cards[6]["id"], "silver_guofeng")
            for card in cards[:6]:
                self.assertEqual(card["category"], "portrait")
                path = config.FRONTEND_DIR / card["preview"].split("?")[0].lstrip("/")
                self.assertEqual(path.stem, card["id"])
                with Image.open(path) as image:
                    self.assertEqual(image.size, (900, 1200))
        with patch.object(main, "IMAGE_MODE", "dreamina"), TestClient(main.app) as client:
            self.assertEqual(main.health()["styles"], 24)
            self.assertEqual(main.list_styles()["styles"][0]["code"], "001")
            response = client.post("/api/transform", data={"style_id": cards[0]["id"]},
                                   files={"image": ("photo.jpg", b"private")})
            self.assertEqual(response.status_code, 404)

    def test_conditioning_only_suppresses_the_template_face(self):
        for style in main.STYLES:
            if not style.get("qwen_reference"):
                continue
            path = main.PREVIEW_DIR / "styles" / (style["id"] + ".jpg")
            original = portrait_worker.load_image(path)
            box = style["qwen_face_box"]
            prepared = portrait_worker.prepare_reference(original, box)
            center = (round((box[0]+box[2])*original.width/2), round((box[1]+box[3])*original.height/2))
            self.assertNotEqual(original.getpixel(center), prepared.getpixel(center))
            self.assertEqual(original.getpixel((0, 0)), prepared.getpixel((0, 0)))

    def test_catalog_reference_regions_match_live_worker(self):
        for style in main.STYLES:
            if not style.get("qwen_reference"):
                continue
            with self.subTest(style=style["id"]):
                path = main.PREVIEW_DIR / "styles" / (style["id"] + ".jpg")
                source = portrait_worker.load_image(path)
                actual = portrait_worker.load_reference(path)
                detail = style.get("qwen_detail_box")
                if not detail:
                    self.assertEqual(actual.size, source.size)
                    continue
                left, top, right, bottom = detail
                x0, y0, x1, y1 = style["qwen_face_box"]
                self.assertTrue(right <= x0 or bottom <= y0 or left >= x1 or top >= y1)
                expected = source.crop((round(left * source.width), round(top * source.height),
                                        round(right * source.width), round(bottom * source.height)))
                self.assertEqual(actual.size, expected.size)
                self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_swordsman_references_costume_without_template_head(self):
        style = main.STYLE_MAP["portrait_swordsman"]
        image = portrait_worker.load_image(main.PREVIEW_DIR / "styles/portrait_swordsman.jpg")
        box = style["qwen_face_box"]
        reference = portrait_worker.load_reference(main.PREVIEW_DIR / "styles/portrait_swordsman.jpg")
        self.assertEqual(reference.size, (333, 732))
        self.assertEqual(reference.tobytes(), image.crop((567, 168, 900, 900)).tobytes())
        for bad in [box, (0.8, 0, 1.1, 1), (0.8, 0, 0.8001, 1)]:
            with self.assertRaises(ValueError):
                portrait_worker.prepare_reference(image, box, bad)

    def test_portrait_queue_and_pickup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("runtime/Scripts/python.exe", "engine.py"):
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()

            def generate(args, **kwargs):
                header, photo = kwargs["input"].split(b"\n", 1)
                self.assertEqual(photo, b"private")
                self.assertEqual(Path(args[-2]), main.PREVIEW_DIR / "styles/portrait_zanhua.jpg")
                opts = json.loads(header)
                self.assertEqual(opts["seed"], 42)
                self.assertEqual(opts["prompt"], main._qwen_prompts()["portrait_zanhua"])
                Image.new("RGB", (576, 768), "red").save(args[-1], "JPEG")

            with patch.multiple(main, IMAGE_MODE="qwen_local", provider=LocalQwenProvider(folder, "768x1024")), \
                    patch.object(db, "DB_PATH", root / "db.sqlite"), patch.object(config, "OUTPUT_DIR", root), \
                    patch("backend.qwen_local._release_qwen") as release, \
                    patch("backend.qwen_local.subprocess.run", side_effect=generate) as worker, \
                    TestClient(main.app, base_url="http://localhost:8000", client=("127.0.0.1", 1234)) as client:
                db.init_db()
                form = dict(files={"image": ("in.jpg", b"private")},
                            data={"style_id": "portrait_zanhua", "prompt": "overwrite", "reference": "user.jpg"})
                denied = client.post("/api/transform", headers={"origin": "https://example.org"}, **form)
                self.assertEqual(denied.status_code, 403)
                worker.assert_not_called()
                reply = client.post("/api/transform", headers={"accept": "application/x-ndjson"}, **form)
                ticket, result = map(json.loads, reply.text.splitlines())
                self.assertEqual(ticket["ticket"]["status"], "pending")
                self.assertEqual(ticket["ticket"]["code"], "A250001")
                self.assertEqual(result["result"]["status"], "ready")
                photo = client.get("/api/photos/A250001").json()
                self.assertEqual(photo["style_name"], "泉州簪花")
                self.assertTrue((root / photo["file_name"]).is_file())
                release.assert_called_once()
                worker.assert_called_once()

    def test_identity_last_even_after_memory_retry(self):
        engine = Mock()
        engine.torch.OutOfMemoryError = MemoryError
        engine.render.side_effect = [MemoryError(), "ok"]
        opts = dict(prompt="portrait", size="768x1024", seed=42)
        self.assertEqual(portrait_worker.render(engine, "scene", "user", opts), "ok")
        self.assertEqual([call.args[2:] for call in engine.render.call_args_list],
                         [(["scene", "user"], 768, 1024, 42), (["scene", "user"], 576, 768, 42)])
