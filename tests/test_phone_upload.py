import io
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend import phone_upload as phone


class PhoneTests(unittest.TestCase):
    def setUp(self):
        phone.sessions.clear()
        self.addCleanup(phone.sessions.clear)
        config = patch.object(phone, "phone_url", return_value="http://192.168.1.12:8003")
        config.start()
        self.addCleanup(config.stop)
        self.screen = TestClient(phone.app, base_url="http://127.0.0.1:8003",
                                 client=("127.0.0.1", 1100), headers={
                                     "Origin": "http://localhost:8000", "X-Screen": "new"})
        self.mobile = TestClient(phone.app, base_url="http://192.168.1.12:8003",
                                 client=("192.168.1.20", 2200))
        self.addCleanup(self.screen.close)
        self.addCleanup(self.mobile.close)
        buf = io.BytesIO()
        Image.new("RGB", (40, 50), "red").save(buf, format="PNG")
        self.photo = buf.getvalue()

    def create(self):
        payload = self.screen.post("/screen/new").json()
        self.assertTrue(payload["qr"].startswith("data:image/png;base64,"))
        key = payload["key"]
        self.screen.headers["X-Screen"] = key
        self.mobile.headers["X-Upload"] = phone.sessions[key].token
        return key

    def test_read_once_and_confirm(self):
        key = self.create()
        self.assertNotEqual(key, self.mobile.headers["X-Upload"])
        self.assertEqual(self.screen.post("/screen/poll").status_code, 204)
        self.assertEqual(self.mobile.post("/phone/status").json()["state"], "scanned")
        self.assertEqual(self.mobile.post("/phone/send", content=self.photo).status_code, 200)
        self.assertEqual(self.mobile.post("/phone/send", content=self.photo).status_code, 409)
        reply = self.screen.post("/screen/poll")
        self.assertEqual(reply.headers["cache-control"], "no-store")
        self.assertEqual(Image.open(io.BytesIO(reply.content)).format, "JPEG")
        self.assertIsNone(phone.sessions[key].photo)
        self.assertEqual(self.screen.post("/screen/poll").status_code, 204)
        self.screen.post("/screen/close?result=accepted")
        self.assertEqual(self.mobile.post("/phone/status").json()["state"], "accepted")

    def test_mobile_cannot_read_or_start_sessions(self):
        key = self.create()
        for path in ("new", "poll", "close"):
            reply = self.mobile.post("/screen/" + path, headers={
                "X-Screen": key, "Origin": "http://localhost:8000"})
            self.assertEqual(reply.status_code, 403)
        self.assertEqual(self.screen.post("/screen/new", headers={"Origin": "https://example.org"}).status_code, 403)
        self.assertEqual(self.mobile.post("/api/album/browse").status_code, 404)
        self.assertEqual(self.mobile.post("/api/transform").status_code, 404)
        self.assertEqual(self.mobile.get("/phone").status_code, 200)

    def test_cancellation_expiry_and_wrong_session(self):
        key = self.create()
        self.mobile.post("/phone/send", content=self.photo)
        other = self.screen.post("/screen/new").json()["key"]
        self.assertEqual(self.screen.post("/screen/poll", headers={"X-Screen": other}).status_code, 204)
        self.screen.post("/screen/close")
        self.assertNotIn(key, phone.sessions)
        self.assertEqual(self.mobile.post("/phone/send", content=self.photo).status_code, 410)
        key = self.create()
        phone.sessions[key].expires = 0
        self.assertEqual(self.mobile.post("/phone/status").status_code, 410)
        self.assertEqual(self.screen.post("/screen/poll").status_code, 410)

    def test_validation_and_retry(self):
        self.create()
        self.assertEqual(self.mobile.post("/phone/send", content=b"bad image").status_code, 422)
        with patch.object(phone, "LIMIT", 2):
            self.assertEqual(self.mobile.post("/phone/send", content=self.photo).status_code, 413)
        self.assertEqual(self.mobile.post("/phone/send", content=self.photo).status_code, 200)
        self.screen.post("/screen/poll")
        self.screen.post("/screen/close?result=rejected")
        self.assertEqual(self.mobile.post("/phone/status").json()["state"], "rejected")
