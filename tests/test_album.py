"""Check photo browsing with temporary folders, never the user's own files."""
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from backend import album


class AlbumTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name).resolve()
        self.roots = {key: folder / key for key in ("album", "desktop", "downloads", "pictures")}
        for root in self.roots.values():
            root.mkdir()
        override = patch.object(album, "ROOTS", self.roots)
        override.start()
        self.addCleanup(override.stop)
        app = FastAPI()
        app.include_router(album.router)
        self.client = TestClient(app, base_url="http://localhost:8000", client=("127.0.0.1", 50000),
                                 headers={"sec-fetch-site": "same-origin", "origin": "http://localhost:8000"})
        self.addCleanup(self.client.close)

    def test_locations_and_subfolders(self):
        for source, root in self.roots.items():
            sub = root / "测试 #1"
            sub.mkdir()
            photo = sub / "人像 #1.JPG"
            Image.new("RGB", (450, 600), "teal").save(photo)
            (root / "ignore.txt").write_text("skip")
            (root / ".private").mkdir()
            with (root / "large.png").open("wb") as stream:
                stream.truncate(album.MAX_BYTES + 1)
            location = {"source": source}
            self.assertEqual(self.client.post("/api/album/browse", json=location).json(),
                             {"folders": [sub.name], "photos": []})
            location["folders"] = [sub.name]
            self.assertEqual(self.client.post("/api/album/browse", json=location).json()["photos"], [photo.name])
            item = dict(location, name=photo.name)
            response = self.client.post("/api/album/photo", json=item)
            self.assertEqual(response.content, photo.read_bytes())
            self.assertEqual(response.headers["cache-control"], "no-store")
            preview = self.client.post("/api/album/photo", json=dict(item, thumbnail=True))
            with Image.open(BytesIO(preview.content)) as image:
                self.assertEqual(image.size, (225, 300))

    def test_only_local_same_origin(self):
        for headers in [{"sec-fetch-site": "cross-site"}, {"origin": "http://localhost:8001"},
                        {"host": "outside.example"}]:
            result = self.client.post("/api/album/browse", json={"source": "pictures"}, headers=headers)
            self.assertEqual(result.status_code, 403)
        with TestClient(self.client.app, base_url="http://localhost:8000", client=("192.168.1.4", 50000),
                        headers={"sec-fetch-site": "same-origin"}) as remote:
            self.assertEqual(remote.post("/api/album/browse", json={"source": "pictures"}).status_code, 403)

    def test_reject_invalid_locations_and_files(self):
        self.assertEqual(self.client.post("/api/album/browse", json={"source": "documents"}).status_code, 422)
        for name in ("..", ".private", "a/b", r"..\outside", "C:", "a:b", "a.", "con.jpg"):
            body = {"source": "desktop", "folders": [name]}
            self.assertEqual(self.client.post("/api/album/browse", json=body).status_code, 404)
        original = self.roots["pictures"] / "test.jpg"
        Image.new("RGB", (20, 20)).save(original)
        os.link(original, self.roots["desktop"] / "linked.jpg")
        (self.roots["desktop"] / "broken.png").write_bytes(b"not an image")
        for name in ("linked.jpg", "broken.png", r"..\pictures\test.jpg", "../pictures/test.jpg"):
            body = {"source": "desktop", "name": name}
            self.assertEqual(self.client.post("/api/album/photo", json=body).status_code, 404)
