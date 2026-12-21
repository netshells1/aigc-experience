"""SQLite 照片与视频取件码：风格前缀加跨日期连续序号。"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional

from . import config

DB_PATH = config.DB_PATH


def _pickup_code(style_code: str, seq: int) -> str:
    group, number = divmod(int(style_code), 100)
    return f"{chr(ord('A') + group)}{number:02d}{seq:04d}"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                date_key TEXT NOT NULL,
                style_id TEXT NOT NULL,
                style_code TEXT NOT NULL,
                style_name TEXT,
                seq INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                media_type TEXT NOT NULL DEFAULT 'image',
                created_at TEXT NOT NULL,
                UNIQUE(date_key, style_code, seq)
            )
            """
        )
        # 兼容旧库平滑升级：若无 media_type 列则自动补充
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(photos)").fetchall()
        }
        if "media_type" not in cols:
            conn.execute(
                "ALTER TABLE photos ADD COLUMN media_type TEXT NOT NULL DEFAULT 'image'"
            )
            conn.execute(
                "UPDATE photos SET media_type = 'video' WHERE lower(file_name) LIKE '%.mp4'"
            )

        if "short_alias" not in cols:
            conn.execute("ALTER TABLE photos ADD COLUMN short_alias TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_photos_alias ON photos(short_alias)")
        if "pickup_seq" not in cols:
            conn.execute("ALTER TABLE photos ADD COLUMN pickup_seq INTEGER")
        if "status" not in cols:
            conn.execute(
                "ALTER TABLE photos ADD COLUMN status TEXT NOT NULL DEFAULT 'ready'"
            )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pickup_seq ON photos(style_code, pickup_seq)")
        # Historical sequences restarted each day. Retain already-issued lookup keys
        # and assign a continuous sequence without changing any stored media path.
        for row in conn.execute(
            "SELECT id, style_code, seq FROM photos WHERE pickup_seq IS NULL ORDER BY date_key, id"
        ).fetchall():
            seq = max(row["seq"], _next_seq(conn, row["style_code"]))
            conn.execute("UPDATE photos SET pickup_seq = ? WHERE id = ?", (seq, row["id"]))

        conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_code ON photos(code)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_photos_day_style ON photos(date_key, style_code)"
        )


def _next_seq(conn: sqlite3.Connection, style_code: str) -> int:
    return conn.execute(
        "SELECT COALESCE(MAX(pickup_seq), 0) + 1 FROM photos WHERE style_code = ?", (style_code,)
    ).fetchone()[0]


def build_relative_path(
    date_key: str,
    style_id: str,
    code: str,
    media_type: str = "image",
) -> str:
    """按 年/月/风格或模板/文件名 生成相对路径（相对 output/）。

    例：
      图片：2026/12/lego/A080001.jpg
      视频：2026/12/cinema_push/B010001.mp4
    """
    year = date_key[:4]
    month = date_key[4:6]
    ext = "mp4" if media_type == "video" else "jpg"
    return f"{year}/{month}/{style_id}/{code}.{ext}"


def resolve_output_path(relative_path: str) -> Path:
    """将库中的相对路径解析为绝对路径。"""
    rel = (relative_path or "").replace("\\", "/").lstrip("/")
    return config.OUTPUT_DIR.joinpath(*rel.split("/")) if rel else config.OUTPUT_DIR


def allocate_code(
    style_id: str,
    style_code: str,
    style_name: str,
    file_name: str = "",
    media_type: str = "image",
) -> dict[str, Any]:
    """原子分配该风格/模板的下一个取件号，并写入记录。"""
    now = datetime.now()
    date_key = now.strftime("%Y%m%d")
    created_at = now.isoformat(timespec="seconds")
    mtype = "video" if media_type == "video" else "image"

    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        next_seq = _next_seq(conn, style_code)
        code = _pickup_code(style_code, next_seq)
        final_name = file_name or build_relative_path(date_key, style_id, code, media_type=mtype)
        conn.execute(
            """
            INSERT INTO photos (
                code, date_key, style_id, style_code, style_name, seq, file_name, media_type, created_at, pickup_seq, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (code, date_key, style_id, style_code, style_name, next_seq, final_name, mtype, created_at, next_seq),
        )
        return {
            "code": code,
            "date_key": date_key,
            "style_id": style_id,
            "style_code": style_code,
            "style_name": style_name,
            "seq": next_seq,
            "file_name": final_name,
            "media_type": mtype,
            "created_at": created_at,
            "status": "pending",
        }


def set_photo_status(code: str, status: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE photos SET status = ? WHERE code = ?", (status, code))


def get_photo_by_code(code: str) -> Optional[dict[str, Any]]:
    text = unicodedata.normalize("NFKC", code or "").upper()
    normalized = "".join(ch for ch in text if ch.isalnum())
    if not normalized:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM photos WHERE code = ? OR short_alias = ?",
            (normalized, normalized),
        ).fetchone()
        match = re.fullmatch(r"([A-Z])([0-9]{2})([0-9]{4}|[1-9][0-9]{4,17})", normalized)
        if not row and match:
            group, number, seq = match.groups()
            style = (ord(group) - ord("A")) * 100 + int(number)
            row = conn.execute(
                "SELECT * FROM photos WHERE style_code = ? AND pickup_seq = ?", (f"{style:03d}", int(seq))
            ).fetchone()
    if not row:
        return None
    record = dict(row)
    record.pop("short_alias")
    record["seq"] = record.pop("pickup_seq")
    record["code"] = _pickup_code(record["style_code"], record["seq"])
    if not record.get("media_type"):
        fname = str(record.get("file_name") or "").lower()
        record["media_type"] = "video" if fname.endswith(".mp4") else "image"
    return record
