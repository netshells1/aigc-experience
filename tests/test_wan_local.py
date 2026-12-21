import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend import config, db, main
from backend.qwen_local import LocalQwenProvider
from backend.wan_local import LocalWanProvider, _release_qwen


class WanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("model/model_index.json", "runtime/Scripts/python.exe"):
            path = self.root / name
            path.parent.mkdir(parents=True)
            path.touch()
        self.wan = LocalWanProvider(str(self.root))

    def test_local_selection_and_template_duration(self):
        with patch.multiple(config, PROVIDER="dreamina", IMAGE_PROVIDER="qwen_local",
                            VIDEO_PROVIDER="wan_local", _FORCE_MOCK=False):
            self.assertEqual(config.resolve_provider("image"), "qwen_local")
            self.assertEqual(config.resolve_provider("video"), "wan_local")
        self.assertEqual(config._normalize_provider_name("WAN_LOCAL"), "wan_local")
        with patch.object(main, "VIDEO_MODE", "wan_local"):
            self.assertEqual(main.health()["video_model"], self.wan.model)
            self.assertEqual({t["duration"] for t in main.list_video_templates()["templates"]}, {5})
        with patch.object(main, "VIDEO_MODE", "dreamina"):
            self.assertEqual({t["duration"] for t in main.list_video_templates()["templates"]}, {15})

    def test_release_only_known_idle_image_service(self):
        for model in ("other", LocalQwenProvider.model):
            calls = []

            def handle(request):
                calls.append(request.url.path)
                if request.method == "GET":
                    return httpx.Response(200, json=dict(model=model, busy=False, loaded=True))
                self.assertEqual(request.headers["X-Local-Eval"], "1")
                return httpx.Response(200)

            client = httpx.Client(base_url=LocalQwenProvider.url, transport=httpx.MockTransport(handle))
            with patch("backend.qwen_local.httpx.Client", return_value=client):
                if model == "other":
                    with self.assertRaises(RuntimeError):
                        _release_qwen()
                    self.assertEqual(calls, ["/health"])
                else:
                    _release_qwen()
                    self.assertEqual(calls, ["/health", "/release"])

    def test_missing_model_fails_without_cloud_submission(self):
        with patch("backend.wan_local.subprocess.run") as launch, self.assertRaises(RuntimeError):
            LocalWanProvider("").transform_video(b"photo", {}, "", self.root / "test.mp4")
        launch.assert_not_called()

    def test_ticket_and_atomic_result(self):
        def run(args, **kwargs):
            header, data = kwargs["input"].split(b"\n", 1)
            params = json.loads(header)
            self.assertEqual(data, b"photo")
            self.assertEqual(params["duration"], 5)
            self.assertNotIn("this person", params["prompt"])
            self.assertNotIn("15 秒", params["prompt"])
            self.assertNotIn("photo", args)
            output = Path(args[-1])
            self.assertEqual(output.suffix, ".part")
            output.write_bytes(b"x" * 2048)
            return subprocess.CompletedProcess(args, 0)

        with patch.multiple(main, VIDEO_MODE="wan_local", video_provider=self.wan), \
                patch.object(db, "DB_PATH", self.root / "test.db"), \
                patch.object(config, "OUTPUT_DIR", self.root), \
                patch("backend.wan_local.shutil.which", return_value="ffmpeg"), \
                patch("backend.wan_local.subprocess.run", side_effect=run) as launch, \
                TestClient(main.app, base_url="http://localhost:8000", client=("127.0.0.1", 1234)) as client:
            db.init_db()
            form = dict(files={"image": ("in.jpg", b"photo")}, data={"template_id": "cinema_push"})
            url = "/api/transform-video"
            denied = client.post(url, headers={"origin": "https://example.org"}, **form)
            self.assertEqual(denied.status_code, 403)
            launch.assert_not_called()
            response = client.post(url, headers={"accept": "application/x-ndjson"}, **form)
            ticket, result = map(json.loads, response.text.splitlines())
            self.assertEqual(ticket["ticket"]["status"], "pending")
            code = ticket["ticket"]["code"]
            self.assertEqual(result["result"]["mode"], "wan_local")
            photo = client.get("/api/photos/" + code).json()
            self.assertEqual(photo["status"], "ready")
            self.assertTrue(photo["video_url"].endswith(".mp4"))
            self.assertTrue((self.root / photo["file_name"]).is_file())
            launch.assert_called_once()
