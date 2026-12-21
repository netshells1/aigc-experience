"""Read-only photo browser for the local kiosk."""
import os
import stat
from io import BytesIO
from pathlib import Path, PureWindowsPath
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from . import config


def photo_roots() -> dict[str, Path]:
    roots = {"album": config.BASE_DIR / "本地相册"}
    # Respect redirected Windows folders, including Downloads on another drive.
    for source, key in {
        "desktop": "Desktop",
        "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
        "pictures": "My Pictures",
    }.items():
        path = Path.home() / source.capitalize()
        if os.name == "nt":
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as reg:
                    path = Path(os.path.expandvars(winreg.QueryValueEx(reg, key)[0]))
            except OSError:
                pass
        if (path.is_absolute() and path.parent != path and path != Path.home()
                and not path.drive.startswith("\\\\")):
            roots[source] = path
    return roots


ROOTS = photo_roots()
MAX_BYTES = 15 * 1024 * 1024
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
HEADERS = {
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


def local_only(request: Request):
    # The rest of the app allows CORS. Photos must stay on this machine and origin.
    origin = request.headers.get("origin")
    if (
        not request.client or request.client.host not in {"127.0.0.1", "::1"}
        or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}
        or request.headers.get("sec-fetch-site") != "same-origin"
        or (origin and origin != str(request.base_url).rstrip("/"))
    ):
        raise HTTPException(403)


router = APIRouter(prefix="/api/album", dependencies=[Depends(local_only)])


class Location(BaseModel):
    source: Literal["album", "desktop", "downloads", "pictures"]
    folders: list[str] = Field(default_factory=list, max_length=48)


class Photo(Location):
    name: str
    thumbnail: bool = False


def visible_entry(parent: Path, name: str) -> tuple[Path, os.stat_result]:
    if (not name or name.startswith(".") or name.endswith((" ", "."))
            or any(c in name for c in "/\\:\0") or
            (os.path.isreserved(name) if hasattr(os.path, "isreserved") else PureWindowsPath(name).is_reserved())):
        raise FileNotFoundError
    path = parent / name
    info = path.lstat()
    flags = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_REPARSE_POINT
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & flags
            or path.resolve(strict=True).parent != parent):
        raise FileNotFoundError
    return path, info


def directory(location: Location) -> Path:
    try:
        folder = ROOTS[location.source]
        if folder.resolve(strict=True) != folder or not folder.is_dir():
            raise FileNotFoundError
        for part in location.folders:
            folder, info = visible_entry(folder, part)
            if not stat.S_ISDIR(info.st_mode):
                raise FileNotFoundError
        return folder
    except (KeyError, OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(404, "Folder unavailable") from exc


def is_photo(path: Path, info: os.stat_result) -> bool:
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and path.suffix.lower() in EXTENSIONS and 0 < info.st_size <= MAX_BYTES)


# POST keeps private names out of URLs and the server's access log.
@router.post("/browse")
def browse(location: Location):
    folder = directory(location)
    folders, photos = [], []
    try:
        for entry in folder.iterdir():
            try:
                path, info = visible_entry(folder, entry.name)
            except (OSError, ValueError, RuntimeError):
                continue
            if stat.S_ISDIR(info.st_mode):
                folders.append(entry.name)
            elif is_photo(path, info):
                photos.append((info.st_mtime_ns, path.name))
    except OSError as exc:
        raise HTTPException(404, "Folder unavailable") from exc
    return JSONResponse({
        "folders": sorted(folders, key=str.casefold),
        "photos": [name for _, name in sorted(photos, reverse=True)],
    }, headers=HEADERS)


@router.post("/photo")
def read_photo(photo: Photo):
    folder = directory(photo)
    try:
        path, info = visible_entry(folder, photo.name)
        if not is_photo(path, info):
            raise HTTPException(404)
        with path.open("rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise HTTPException(404)
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413)
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP", "GIF")) as image:
            if image.width * image.height > 40_000_000:
                raise HTTPException(413)
            if not photo.thumbnail:
                return Response(raw, media_type=Image.MIME[image.format], headers=HEADERS)
            image.thumbnail((300, 300))
            preview = ImageOps.exif_transpose(image).convert("RGB")
            data = BytesIO()
            preview.save(data, "JPEG", quality=85, exif=b"")
            return Response(data.getvalue(), media_type="image/jpeg", headers=HEADERS)
    except (OSError, RuntimeError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(404, "Photo unavailable") from exc
