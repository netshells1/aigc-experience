import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import yaml
from PIL import Image

from backend import config
from backend.qwen_local import LocalQwenProvider


class QwenTests(unittest.TestCase):
    def setUp(self):
        self.provider = LocalQwenProvider("", "768x1024")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / ".test.jpg.part"
        self.style = {"name_zh": "水彩", "prompt": "watercolor of {subject}"}

    def test_independent_selection(self):
        with patch.multiple(config, IMAGE_PROVIDER="qwen_local", VIDEO_PROVIDER="",
                            PROVIDER="dreamina", _FORCE_MOCK=False):
            self.assertEqual(config.resolve_provider("image"), "qwen_local")
            self.assertEqual(config.resolve_provider("video"), "dreamina")

    def test_local_job_preserves_resolution_and_retries_only_busy(self):
        buf = io.BytesIO()
        Image.new("RGB", (768, 1024), "orange").save(buf, "PNG")
        requests = []

        def stub(request):
            self.assertEqual(request.url.host, "127.0.0.1")
            self.assertEqual(request.url.port, 8012)
            requests.append(request.url.path)
            if request.url.path == "/health":
                return httpx.Response(200, json={"model": self.provider.model})
            self.assertEqual(request.headers["X-Local-Eval"], "1")
            self.assertIn(b"watercolor of this person", request.content)
            self.assertIn(b"768x1024", request.content)
            return httpx.Response(409) if len(requests) == 2 else httpx.Response(200, content=buf.getvalue())

        client = httpx.Client(base_url=self.provider.url, transport=httpx.MockTransport(stub))
        with patch("backend.qwen_local.httpx.Client", return_value=client) as factory, \
                patch("backend.qwen_local.time.sleep"):
            self.provider.transform(b"photo", self.style, "this person", self.output)
        self.assertFalse(factory.call_args.kwargs["trust_env"])
        self.assertFalse(factory.call_args.kwargs["follow_redirects"])
        self.assertEqual(requests, ["/health", "/generate", "/generate"])
        with Image.open(self.output) as result:
            self.assertEqual((result.format, result.size), ("JPEG", (768, 1024)))

    def test_wrong_service_does_not_receive_photo(self):
        def wrong_service(request):
            self.assertEqual(request.method, "GET")
            return httpx.Response(200, json={"model": "other"})
        client = httpx.Client(base_url=self.provider.url, transport=httpx.MockTransport(wrong_service))
        with patch("backend.qwen_local.httpx.Client", return_value=client), self.assertRaises(RuntimeError):
            self.provider.transform(b"private", self.style, "this person", self.output)
        self.assertFalse(self.output.exists())

    def test_style_catalog(self):
        from backend.providers import _build_style_prompt
        styles = yaml.safe_load(config.STYLES_FILE.read_text(encoding="utf8"))["styles"]
        for style in styles:
            with self.subTest(style=style["id"]):
                prompt = _build_style_prompt(style, "this person")
                self.assertTrue(0 < len(prompt) <= 1200)
                self.assertNotIn("{subject}", prompt)
                if style.get("fixed_prompt"):
                    self.assertEqual(prompt, style["prompt"])

    def test_local_catalog_and_previously_open_pages_use_complete_instructions(self):
        from backend import main
        from backend.providers import _build_style_prompt

        with patch.object(main, "IMAGE_MODE", "qwen_local"):
            self.assertEqual({s["id"] for s in main.STYLES}, set(main._qwen_prompts()))
            self.assertEqual(len({s["qwen_prompt"] for s in main.STYLES}), len(main.STYLES))
            for style in main.STYLES:
                with self.subTest(style=style["id"]):
                    self.assertTrue(0 <= style["qwen_seed"] < 2**31)
                    expected = style["qwen_prompt"]
                    self.assertTrue(0 < len(expected) <= 1200)
                    self.assertNotIn("{subject}", expected)
                    current = main._localize(style, "zh", main.STYLE_CODES, main.CATEGORIES)
                    self.assertEqual(current["prompt"], expected)
                    previous = style["prompt"].replace("{subject}", "this person")
                    for prompt in ("", previous, current["prompt"]):
                        item = main._request_item(style, prompt)
                        self.assertEqual(_build_style_prompt(item, "this person"), expected)

    def test_updated_presets_keep_their_seed_without_changing_an_explicit_prompt(self):
        from backend import main

        style = main.STYLE_MAP["pixel"]
        old = style["qwen_prompt"]
        current = "将画面重绘为方块像素画。"
        with patch.object(main, "IMAGE_MODE", "qwen_local"), \
                patch.object(main, "_qwen_prompts", return_value={"pixel": current}):
            card = next(s for s in main.list_styles()["styles"] if s["id"] == "pixel")
            self.assertEqual(card["prompt"], current)
            for value in ("", old, current):
                item = main._request_item(style, value)
                self.assertEqual(item["prompt"], current)
                self.assertTrue(item["fixed_prompt"])
                self.assertEqual(item["qwen_seed"], style["qwen_seed"])
            self.assertEqual(main._request_item(style, "另一种色调")["prompt"], "另一种色调")
            self.assertEqual(style["qwen_prompt"], old)

    def test_local_prompts_respect_custom_requests_and_leave_other_modes_alone(self):
        from backend import main

        style = main.STYLE_MAP["pixel"]
        with patch.object(main, "IMAGE_MODE", "qwen_local"):
            self.assertEqual(main._request_item(style, "自定义")["prompt"], "自定义")
            fixed = main.STYLE_MAP["silver_guofeng"]
            self.assertEqual(main._request_item(fixed, "自定义")["prompt"], fixed["qwen_prompt"])
            for video in main.VIDEO_TEMPLATES:
                self.assertEqual(main._request_item(video, ""), video)
        with patch.object(main, "IMAGE_MODE", "dreamina"):
            self.assertEqual(main._request_item(style, ""), style)
            self.assertEqual(main._localize(style, "en", main.STYLE_CODES, main.CATEGORIES)["prompt"],
                             style["prompt"])
