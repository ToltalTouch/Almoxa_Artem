from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = Path(os.environ.get("ALMOX_DB_PATH", str(DATA_DIR / "almoxarifado.db")))


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_cursor() -> Iterator[sqlite3.Cursor]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                barcode TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Geral',
                location TEXT NOT NULL DEFAULT '',
                unit TEXT NOT NULL DEFAULT 'un',
                quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                min_quantity INTEGER NOT NULL DEFAULT 0 CHECK (min_quantity >= 0),
                description TEXT NOT NULL DEFAULT '',
                photo_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        # Migração segura para bancos existentes sem a coluna photo_path
        cur.execute("PRAGMA table_info(items)")
        existing_cols = {row["name"] for row in cur.fetchall()}
        if "photo_path" not in existing_cols:
            cur.execute("ALTER TABLE items ADD COLUMN photo_path TEXT NOT NULL DEFAULT ''")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER,
                item_name TEXT NOT NULL,
                barcode TEXT NOT NULL,
                type TEXT NOT NULL CHECK (type IN ('entrada', 'saida', 'ajuste', 'cadastro')),
                delta INTEGER NOT NULL,
                previous_qty INTEGER NOT NULL,
                new_qty INTEGER NOT NULL,
                operator TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE SET NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS sequences (
                name TEXT PRIMARY KEY,
                value INTEGER NOT NULL
            )
            """
        )
        cur.execute(
            "INSERT OR IGNORE INTO sequences (name, value) VALUES ('barcode', 0)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_items_barcode ON items(barcode)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_items_category ON items(category)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_movements_created ON movements(created_at DESC)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_movements_item ON movements(item_id)"
        )


def sanitize_barcode(code: str) -> str:
    cleaned = code.strip().upper()
    cleaned = re.sub(r"\s+", "-", cleaned)
    return cleaned


def generate_unique_barcode(cur: sqlite3.Cursor) -> str:
    """Generate a guaranteed-unique Code 128 barcode like ALM000001."""
    cur.execute("SELECT value FROM sequences WHERE name = 'barcode'")
    row = cur.fetchone()
    seq = int(row["value"]) if row else 0

    while True:
        seq += 1
        candidate = f"ALM{seq:06d}"
        cur.execute("SELECT 1 FROM items WHERE barcode = ? COLLATE NOCASE", (candidate,))
        if cur.fetchone():
            continue
        cur.execute("SELECT 1 FROM movements WHERE barcode = ? COLLATE NOCASE", (candidate,))
        if cur.fetchone():
            continue
        cur.execute(
            "INSERT INTO sequences (name, value) VALUES ('barcode', ?) "
            "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
            (seq,),
        )
        return candidate


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    if "photo_path" in d:
        d["photo_url"] = f"/api/uploads/{d['photo_path']}" if d.get("photo_path") else ""
    return d
