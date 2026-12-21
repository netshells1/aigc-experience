"""Single-process phone dropbox. Only the local screen can issue codes or read a photo."""
import asyncio
import base64
import io
import ipaddress
import os
import secrets
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from . import config

PORT = 8003
TTL = 180
LIMIT = 15 * 1024 * 1024
ORIGINS = [f"http://{host}:{port}" for host in ("127.0.0.1", "localhost")
           for port in {8000, 8002, config.PORT}]
LAN = [ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
PUBLIC = os.getenv("PHONE_UPLOAD_URL", "").strip().rstrip("/")
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["POST"],
                   allow_headers=["X-Screen"], expose_headers=["X-Transfer"], max_age=600)


@dataclass
class Session:
    token: str
    expires: float
    state: str = "waiting"
    photo: bytes | None = None


sessions: dict[str, Session] = {}


def phone_url():
    if PUBLIC:
        parsed = urlsplit(PUBLIC)
        if parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise HTTPException(503, "Configure a dedicated HTTPS origin")
        return PUBLIC
    ip = os.getenv("PHONE_LAN_IP", "").strip()
    try:
        if not ip:
            # UDP connect selects a route without sending any application data.
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("192.0.2.1", 80))
                ip = sock.getsockname()[0]
        if any(ipaddress.ip_address(ip) in net for net in LAN):
            return f"http://{ip}:{PORT}"
    except (ValueError, OSError):
        pass
    raise HTTPException(503, "No LAN interface")


@app.middleware("http")
async def limit_access(request: Request, call_next):
    ip = ipaddress.ip_address(request.client.host) if request.client else None
    if not ip or not (ip.is_loopback or any(ip in net for net in LAN)):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                             "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
    return response


def screen(request: Request):
    if not (request.client and request.client.host in ("127.0.0.1", "::1")
            and request.url.hostname in ("localhost", "127.0.0.1")
            and request.headers.get("origin") in ORIGINS and request.headers.get("x-screen")):
        raise HTTPException(403)


def active(session):
    if session is None or session.expires <= time.monotonic():
        raise HTTPException(410)
    return session


def from_phone(request: Request):
    token = request.headers.get("x-upload")
    return active(next((s for s in sessions.values() if s.token == token), None))


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "phone-upload"}


@app.get("/phone")
async def mobile():
    return FileResponse(config.FRONTEND_DIR / "phone.html")


@app.post("/screen/new", dependencies=[Depends(screen)])
async def new():
    url = phone_url()
    if len(sessions) >= 16:
        raise HTTPException(429)
    key = secrets.token_urlsafe(24)
    session = Session(secrets.token_urlsafe(24), time.monotonic() + TTL)
    buf = io.BytesIO()
    qrcode.make(f"{url}/phone#{session.token}", box_size=7, border=4).save(buf, format="PNG")
    sessions[key] = session
    asyncio.get_running_loop().call_later(TTL, sessions.pop, key, None)
    return {"key": key, "qr": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            "seconds": TTL, "lan": not PUBLIC, "wifi": os.getenv("PHONE_WIFI_NAME", "")}


@app.post("/screen/poll", dependencies=[Depends(screen)])
async def poll(request: Request):
    session = active(sessions.get(request.headers["x-screen"]))
    if session.photo is None:
        return Response(status_code=204, headers={"X-Transfer": session.state})
    photo, session.photo = session.photo, None
    session.state = "checking"
    return Response(photo, media_type="image/jpeg")


@app.post("/screen/close", dependencies=[Depends(screen)])
async def close(request: Request, result: str = "cancelled"):
    key = request.headers["x-screen"]
    session = sessions.get(key)
    if session:
        session.photo = None
        if session.state == "checking" and result in ("accepted", "rejected"):
            session.state = result
            asyncio.get_running_loop().call_later(10, sessions.pop, key, None)
        else:
            sessions.pop(key, None)
    return Response(status_code=204)


@app.post("/phone/status")
async def status(request: Request):
    session = from_phone(request)
    if session.state == "waiting":
        session.state = "scanned"
    return {"state": session.state, "seconds": max(0, int(session.expires - time.monotonic()))}


def normalize(data):
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 24_000_000 or not 0.35 <= image.width/image.height <= 2.9:
                raise HTTPException(422)
            image.thumbnail((2560, 2560))
            result = ImageOps.exif_transpose(image).convert("RGB")
            out = io.BytesIO()
            result.save(out, format="JPEG", quality=95, subsampling=0)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422) from exc


@app.post("/phone/send")
async def send(request: Request):
    session = from_phone(request)
    if session.state not in ("waiting", "scanned"):
        raise HTTPException(409)
    length = request.headers.get("content-length", "")
    if not length.isdigit() or not 0 < int(length) <= LIMIT:
        raise HTTPException(413)
    session.state = "sending"
    try:
        data = await asyncio.wait_for(request.body(), timeout=30)
        if len(data) != int(length):
            raise HTTPException(400)
        photo = await run_in_threadpool(normalize, data)
        if from_phone(request) is not session:
            raise HTTPException(410)
        session.photo = photo
        session.state = "sent"
        return {"ok": True}
    except asyncio.TimeoutError as exc:
        raise HTTPException(408) from exc
    finally:
        if session.state == "sending":
            session.state = "scanned"
