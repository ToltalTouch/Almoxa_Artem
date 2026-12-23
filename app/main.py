from __future__ import annotations

import io
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from app.barcodes import (
    generate_barcode_png,
    generate_barcode_svg,
    generate_labels_pdf,
    generate_qr_svg,
)
from app.catalog import DEFAULT_CATEGORIES, build_papelaria_catalog
from app.certs import CUSTOM_DOMAIN, get_local_ips
from app.database import (
    UPLOADS_DIR,
    db_cursor,
    generate_unique_barcode,
    init_db,
    now_iso,
    row_to_dict,
    sanitize_barcode,
)
from app.system_utils import (
    check_domain_resolution,
    get_autostart_status,
    set_autostart,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

HTTP_PORT = int(os.environ.get("ALMOX_HTTP_PORT", "8000"))
HTTPS_PORT = int(os.environ.get("ALMOX_HTTPS_PORT", "8443"))
RUNTIME_PORTS: dict[str, list[int]] = {
    "http": [HTTP_PORT],
    "https": [HTTPS_PORT],
}
MAX_PHOTO_BYTES = 15 * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Artemísia Papelaria Alternativa — Almoxarifado",
    description="Sistema local de controle de almoxarifado da Artemísia Papelaria Alternativa.",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    barcode: str | None = Field(default=None, max_length=64)
    category: str = Field(default="Geral", max_length=80)
    location: str = Field(default="", max_length=80)
    unit: str = Field(default="un", max_length=20)
    quantity: int = Field(default=0, ge=0)
    min_quantity: int = Field(default=0, ge=0)
    description: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=80)


class ItemUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    barcode: str | None = Field(default=None, max_length=64)
    category: str = Field(default="Geral", max_length=80)
    location: str = Field(default="", max_length=80)
    unit: str = Field(default="un", max_length=20)
    quantity: int | None = Field(default=None, ge=0)
    min_quantity: int = Field(default=0, ge=0)
    description: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=80)


class StockMoveRequest(BaseModel):
    action: Literal["add", "remove", "set"]
    amount: int = Field(..., ge=0)
    operator: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=300)


class AutostartToggle(BaseModel):
    enabled: bool


def _format_url(scheme: str, host: str, port: int) -> str:
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def _primary_https_port() -> int:
    ports = RUNTIME_PORTS.get("https") or [HTTPS_PORT]
    return 443 if 443 in ports else ports[0]


def _primary_http_port() -> int:
    ports = RUNTIME_PORTS.get("http") or [HTTP_PORT]
    return 80 if 80 in ports else ports[0]


def _delete_photo_file(filename: str) -> None:
    if not filename:
        return
    safe_name = Path(filename).name
    target = UPLOADS_DIR / safe_name
    try:
        if target.exists() and target.is_file():
            target.unlink()
    except OSError:
        pass


def _validate_barcode_chars(code: str) -> str:
    cleaned = sanitize_barcode(code)
    if not cleaned:
        raise HTTPException(status_code=400, detail="Código de barras inválido.")
    if not all(32 <= ord(ch) <= 126 for ch in cleaned):
        raise HTTPException(
            status_code=400,
            detail="O código de barras deve conter apenas letras sem acento, números e símbolos simples.",
        )
    return cleaned


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/info")
def get_info():
    lan_ips = get_local_ips()
    active_https = _primary_https_port()
    active_http = _primary_http_port()
    https_urls = [_format_url("https", ip, active_https) for ip in lan_ips]
    http_urls = [_format_url("http", ip, active_http) for ip in lan_ips]
    primary_mobile_url = https_urls[0] if https_urls else _format_url("https", "localhost", active_https)
    domain_info = check_domain_resolution(CUSTOM_DOMAIN)
    domain_url = _format_url("https", CUSTOM_DOMAIN, active_https)
    autostart = get_autostart_status()

    with db_cursor() as cur:
        cur.execute(
            """
            SELECT
                COUNT(*) AS total_items,
                COALESCE(SUM(quantity), 0) AS total_units,
                COALESCE(SUM(CASE WHEN quantity = 0 THEN 1 ELSE 0 END), 0) AS zero_stock_count,
                COALESCE(SUM(CASE WHEN quantity > 0 AND min_quantity > 0 AND quantity <= min_quantity THEN 1 ELSE 0 END), 0) AS low_stock_count
            FROM items
            """
        )
        stats = dict(cur.fetchone())

        cur.execute(
            "SELECT DISTINCT category FROM items WHERE TRIM(category) != '' ORDER BY category COLLATE NOCASE"
        )
        db_categories = [row["category"] for row in cur.fetchall()]
        seen = {c.lower() for c in db_categories}
        categories = list(db_categories)
        for cat in DEFAULT_CATEGORIES:
            if cat.lower() not in seen:
                categories.append(cat)
                seen.add(cat.lower())

    return {
        "lan_ips": lan_ips,
        "http_port": active_http,
        "https_port": active_https,
        "https_urls": https_urls,
        "http_urls": http_urls,
        "primary_mobile_url": primary_mobile_url,
        "custom_domain": CUSTOM_DOMAIN,
        "domain_url": domain_url,
        "domain_info": domain_info,
        "autostart": autostart,
        "stats": stats,
        "categories": categories,
    }


@app.get("/api/system/autostart")
def api_get_autostart():
    return get_autostart_status()


@app.post("/api/system/autostart")
def api_set_autostart(payload: AutostartToggle):
    return set_autostart(payload.enabled)


@app.get("/api/qr-access.svg")
def get_access_qr(url: str | None = Query(default=None)):
    if not url:
        lan_ips = get_local_ips()
        active_https = _primary_https_port()
        url = (
            _format_url("https", lan_ips[0], active_https)
            if lan_ips
            else _format_url("https", "localhost", active_https)
        )
    svg_bytes = generate_qr_svg(url, size=200)
    return Response(content=svg_bytes, media_type="image/svg+xml")


@app.get("/api/items")
def list_items(
    q: str = Query(default=""),
    category: str = Query(default=""),
    status: Literal["all", "low", "zero", "ok"] = Query(default="all"),
    sort: Literal["name", "qty_asc", "qty_desc", "recent"] = Query(default="name"),
):
    clauses: list[str] = []
    params: list[object] = []

    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(name LIKE ? OR barcode LIKE ? OR category LIKE ? OR location LIKE ? OR description LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    if category.strip() and category.strip().lower() != "todas":
        clauses.append("category = ? COLLATE NOCASE")
        params.append(category.strip())

    if status == "zero":
        clauses.append("quantity = 0")
    elif status == "low":
        clauses.append("((min_quantity > 0 AND quantity <= min_quantity) OR quantity = 0)")
    elif status == "ok":
        clauses.append("(quantity > 0 AND (min_quantity = 0 OR quantity > min_quantity))")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "name": "name COLLATE NOCASE ASC",
        "qty_asc": "quantity ASC, name COLLATE NOCASE ASC",
        "qty_desc": "quantity DESC, name COLLATE NOCASE ASC",
        "recent": "updated_at DESC, id DESC",
    }
    order_sql = order_map[sort]

    with db_cursor() as cur:
        cur.execute(f"SELECT * FROM items {where_sql} ORDER BY {order_sql}", params)
        items = [row_to_dict(r) for r in cur.fetchall()]

    return {"items": items, "count": len(items)}


@app.post("/api/items", status_code=201)
def create_item(payload: ItemCreate):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="O nome do item é obrigatório.")

    category = payload.category.strip() or "Geral"
    location = payload.location.strip()
    unit = payload.unit.strip() or "un"
    description = payload.description.strip()
    operator = payload.operator.strip()
    now = now_iso()

    with db_cursor() as cur:
        if payload.barcode and payload.barcode.strip():
            code = _validate_barcode_chars(payload.barcode)
        else:
            code = generate_unique_barcode(cur)

        try:
            cur.execute(
                """
                INSERT INTO items (
                    barcode, name, category, location, unit,
                    quantity, min_quantity, description, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    name,
                    category,
                    location,
                    unit,
                    payload.quantity,
                    payload.min_quantity,
                    description,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail=f"Já existe um item cadastrado com o código de barras '{code}'.",
            )

        item_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO movements (
                item_id, item_name, barcode, type, delta,
                previous_qty, new_qty, operator, note, created_at
            ) VALUES (?, ?, ?, 'cadastro', ?, 0, ?, ?, ?, ?)
            """,
            (
                item_id,
                name,
                code,
                payload.quantity,
                payload.quantity,
                operator,
                "Cadastro inicial do item",
                now,
            ),
        )
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        item = row_to_dict(cur.fetchone())

    return {"item": item}


@app.get("/api/items/barcode/{barcode}")
def get_item_by_barcode(barcode: str):
    cleaned = sanitize_barcode(barcode)
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE barcode = ? COLLATE NOCASE", (cleaned,))
        item = row_to_dict(cur.fetchone())
        if not item:
            raise HTTPException(
                status_code=404,
                detail=f"Nenhum item encontrado para o código '{cleaned}'.",
            )
        cur.execute(
            "SELECT * FROM movements WHERE item_id = ? ORDER BY id DESC LIMIT 15",
            (item["id"],),
        )
        movements = [dict(r) for r in cur.fetchall()]
    return {"item": item, "movements": movements}


@app.get("/api/items/{item_id}")
def get_item(item_id: int):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        item = row_to_dict(cur.fetchone())
        if not item:
            raise HTTPException(status_code=404, detail="Item não encontrado.")
        cur.execute(
            "SELECT * FROM movements WHERE item_id = ? ORDER BY id DESC LIMIT 30",
            (item_id,),
        )
        movements = [dict(r) for r in cur.fetchall()]
    return {"item": item, "movements": movements}


@app.put("/api/items/{item_id}")
def update_item(item_id: int, payload: ItemUpdate):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="O nome do item é obrigatório.")

    now = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        existing = row_to_dict(cur.fetchone())
        if not existing:
            raise HTTPException(status_code=404, detail="Item não encontrado.")

        new_barcode = existing["barcode"]
        if payload.barcode is not None and payload.barcode.strip():
            new_barcode = _validate_barcode_chars(payload.barcode)

        new_qty = existing["quantity"] if payload.quantity is None else payload.quantity

        try:
            cur.execute(
                """
                UPDATE items
                SET barcode = ?, name = ?, category = ?, location = ?, unit = ?,
                    quantity = ?, min_quantity = ?, description = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_barcode,
                    name,
                    payload.category.strip() or "Geral",
                    payload.location.strip(),
                    payload.unit.strip() or "un",
                    new_qty,
                    payload.min_quantity,
                    payload.description.strip(),
                    now,
                    item_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail=f"O código de barras '{new_barcode}' já está em uso por outro item.",
            )

        if new_qty != existing["quantity"]:
            delta = new_qty - existing["quantity"]
            cur.execute(
                """
                INSERT INTO movements (
                    item_id, item_name, barcode, type, delta,
                    previous_qty, new_qty, operator, note, created_at
                ) VALUES (?, ?, ?, 'ajuste', ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    name,
                    new_barcode,
                    delta,
                    existing["quantity"],
                    new_qty,
                    payload.operator.strip(),
                    "Ajuste manual pela edição do item",
                    now,
                ),
            )

        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        updated = row_to_dict(cur.fetchone())

    return {"item": updated}


@app.delete("/api/items/{item_id}")
def delete_item(item_id: int):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        existing = row_to_dict(cur.fetchone())
        if not existing:
            raise HTTPException(status_code=404, detail="Item não encontrado.")
        cur.execute("DELETE FROM items WHERE id = ?", (item_id,))
    _delete_photo_file(existing.get("photo_path", ""))
    return {"deleted": True, "id": item_id}


@app.post("/api/items/{item_id}/photo")
async def upload_item_photo(item_id: int, file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Arquivo de imagem vazio.")
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Imagem muito grande (máximo 15 MB).")

    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        img.thumbnail((900, 900), Image.Resampling.LANCZOS)
    except Exception:
        raise HTTPException(status_code=400, detail="Arquivo inválido. Envie uma imagem JPG, PNG ou WEBP.")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    new_filename = f"item_{item_id}_{uuid.uuid4().hex[:10]}.webp"
    dest = UPLOADS_DIR / new_filename

    now = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        existing = row_to_dict(cur.fetchone())
        if not existing:
            raise HTTPException(status_code=404, detail="Item não encontrado.")

        img.save(dest, format="WEBP", quality=84, method=4)
        old_file = existing.get("photo_path", "")

        cur.execute(
            "UPDATE items SET photo_path = ?, updated_at = ? WHERE id = ?",
            (new_filename, now, item_id),
        )
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        updated = row_to_dict(cur.fetchone())

    if old_file and old_file != new_filename:
        _delete_photo_file(old_file)

    return {"item": updated}


@app.delete("/api/items/{item_id}/photo")
def remove_item_photo(item_id: int):
    now = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        existing = row_to_dict(cur.fetchone())
        if not existing:
            raise HTTPException(status_code=404, detail="Item não encontrado.")
        old_file = existing.get("photo_path", "")
        cur.execute(
            "UPDATE items SET photo_path = '', updated_at = ? WHERE id = ?",
            (now, item_id),
        )
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        updated = row_to_dict(cur.fetchone())

    _delete_photo_file(old_file)
    return {"item": updated}


@app.get("/api/uploads/{filename}")
def serve_upload(filename: str):
    safe_name = Path(filename).name
    if safe_name != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")
    target = UPLOADS_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Foto não encontrada.")
    return FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/items/{item_id}/move")
def move_stock(item_id: int, payload: StockMoveRequest):
    if payload.action in ("add", "remove") and payload.amount <= 0:
        raise HTTPException(status_code=400, detail="A quantidade deve ser maior que zero.")

    now = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        item = row_to_dict(cur.fetchone())
        if not item:
            raise HTTPException(status_code=404, detail="Item não encontrado.")

        prev_qty = int(item["quantity"])
        if payload.action == "add":
            new_qty = prev_qty + payload.amount
            delta = payload.amount
            move_type = "entrada"
        elif payload.action == "remove":
            if payload.amount > prev_qty:
                raise HTTPException(
                    status_code=400,
                    detail=f"Estoque insuficiente! Disponível: {prev_qty} {item['unit']}.",
                )
            new_qty = prev_qty - payload.amount
            delta = -payload.amount
            move_type = "saida"
        else:
            new_qty = payload.amount
            delta = new_qty - prev_qty
            move_type = "ajuste"

        cur.execute(
            "UPDATE items SET quantity = ?, updated_at = ? WHERE id = ?",
            (new_qty, now, item_id),
        )
        cur.execute(
            """
            INSERT INTO movements (
                item_id, item_name, barcode, type, delta,
                previous_qty, new_qty, operator, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                item["name"],
                item["barcode"],
                move_type,
                delta,
                prev_qty,
                new_qty,
                payload.operator.strip(),
                payload.note.strip(),
                now,
            ),
        )
        move_id = cur.lastrowid
        cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        updated_item = row_to_dict(cur.fetchone())
        cur.execute("SELECT * FROM movements WHERE id = ?", (move_id,))
        movement = row_to_dict(cur.fetchone())

    return {"item": updated_item, "movement": movement}


@app.get("/api/movements")
def list_movements(
    item_id: int | None = Query(default=None),
    move_type: str = Query(default="", alias="type"),
    limit: int = Query(default=100, ge=1, le=500),
):
    clauses: list[str] = []
    params: list[object] = []

    if item_id is not None:
        clauses.append("item_id = ?")
        params.append(item_id)
    if move_type.strip() and move_type.strip().lower() != "todos":
        clauses.append("type = ?")
        params.append(move_type.strip().lower())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    with db_cursor() as cur:
        cur.execute(
            f"SELECT * FROM movements {where_sql} ORDER BY id DESC LIMIT ?",
            params,
        )
        rows = [dict(r) for r in cur.fetchall()]

    return {"movements": rows, "count": len(rows)}


@app.get("/api/barcode/{code}.svg")
def barcode_svg(code: str):
    cleaned = _validate_barcode_chars(code)
    svg_bytes = generate_barcode_svg(cleaned)
    return Response(
        content=svg_bytes,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/barcode/{code}.png")
def barcode_png(code: str):
    cleaned = _validate_barcode_chars(code)
    png_bytes = generate_barcode_png(cleaned)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=3600",
            "Content-Disposition": f'inline; filename="barcode-{cleaned}.png"',
        },
    )


@app.post("/api/seed/papelaria")
def seed_papelaria_items():
    """Populate default stationery raw materials without duplicating existing items."""
    catalog = build_papelaria_catalog()
    now = now_iso()
    created: list[dict] = []
    skipped = 0

    with db_cursor() as cur:
        for entry in catalog:
            cur.execute(
                "SELECT id FROM items WHERE LOWER(TRIM(name)) = LOWER(TRIM(?))",
                (entry["name"],),
            )
            if cur.fetchone():
                skipped += 1
                continue

            code = generate_unique_barcode(cur)
            cur.execute(
                """
                INSERT INTO items (
                    barcode, name, category, location, unit,
                    quantity, min_quantity, description, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    entry["name"],
                    entry["category"],
                    entry["location"],
                    entry["unit"],
                    entry["quantity"],
                    entry["min_quantity"],
                    entry["description"],
                    now,
                    now,
                ),
            )
            item_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO movements (
                    item_id, item_name, barcode, type, delta,
                    previous_qty, new_qty, operator, note, created_at
                ) VALUES (?, ?, ?, 'cadastro', 0, 0, 0, 'Sistema', 'Catálogo inicial da Papelaria Artemísia', ?)
                """,
                (item_id, entry["name"], code, now),
            )
            cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
            created.append(dict(cur.fetchone()))

    return {"created_count": len(created), "skipped_count": skipped, "created": created}


@app.get("/api/pdf/barcodes")
def download_barcodes_pdf(
    layout: Literal["standard", "large", "compact"] = Query(default="standard"),
    category: str = Query(default=""),
    ids: str = Query(default=""),
    copies: int = Query(default=1, ge=1, le=20),
    inline: bool = Query(default=False),
):
    clauses: list[str] = []
    params: list[object] = []

    if ids.strip():
        parsed_ids: list[int] = []
        for part in ids.split(","):
            part = part.strip()
            if part.isdigit():
                parsed_ids.append(int(part))
        if parsed_ids:
            placeholders = ",".join("?" for _ in parsed_ids)
            clauses.append(f"id IN ({placeholders})")
            params.extend(parsed_ids)

    if category.strip() and category.strip().lower() != "todas":
        clauses.append("category = ? COLLATE NOCASE")
        params.append(category.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with db_cursor() as cur:
        cur.execute(
            f"SELECT * FROM items {where_sql} ORDER BY location COLLATE NOCASE ASC, name COLLATE NOCASE ASC",
            params,
        )
        items = [dict(r) for r in cur.fetchall()]

    pdf_bytes = generate_labels_pdf(items, layout=layout, copies=copies)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="etiquetas-almoxarifado.pdf"'
        },
    )


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
