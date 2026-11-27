import io
import os
import re
import shutil
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager
from typing import Optional, Dict, Any, List
from pathlib import Path
from PIL import Image, ImageOps
from fastapi import FastAPI, HTTPException, Depends, Query, File, UploadFile, Form, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.db import get_connection, init_db, get_default_db_path, get_data_dir
from core.paths import get_app_dir, get_exports_dir
from core.version import APP_NAME, APP_VERSION
from core.models import Site, Item
from core.calc import compute_gapji
from core.sorting import sort_items, sort_photos
from photoboard.image_processor import extract_metadata
from exporter.context import build_context, format_photo_date
from exporter.pdf_doc import export_pdf
from exporter.xlsx_doc import export_xlsx
from ai.settings import get_masked_settings, save_settings, get_provider_config, is_masked_key
from ai.providers import build_provider, AIProviderError
from ai.ingest import ingest_file, IMAGE_EXTS
from ai.extract import extract_candidates
from ai.log import sanitize_secrets

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Safety Cash API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()

def _dump_model(model: BaseModel, **kwargs) -> Dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(**kwargs)
    return model.dict(**kwargs)

# --- Request / Response Models ---
class SiteCreate(BaseModel):
    name: str = Field(..., min_length=1)
    company: Optional[str] = ""
    address: Optional[str] = ""
    ceo: Optional[str] = ""
    contract_amount: Optional[int] = 0
    period: Optional[str] = ""
    client: Optional[str] = ""
    safety_budget: Optional[int] = 0
    safety_manager: Optional[str] = ""
    site_manager: Optional[str] = ""
    opening: Optional[Dict[int, int]] = None

class SiteUpdate(BaseModel):
    name: Optional[str] = None
    company: Optional[str] = None
    address: Optional[str] = None
    ceo: Optional[str] = None
    contract_amount: Optional[int] = None
    period: Optional[str] = None
    client: Optional[str] = None
    safety_budget: Optional[int] = None
    safety_manager: Optional[str] = None
    site_manager: Optional[str] = None

class MonthCreate(BaseModel):
    ym: str
    copy_from: Optional[str] = None
    copy_items: bool = False
    overwrite: bool = False

class MonthUpdate(BaseModel):
    progress_rate: Optional[float] = None
    written_date: Optional[str] = None

class PullPreviousRequest(BaseModel):
    progress: bool = True
    items: bool = False

class ItemCreate(BaseModel):
    category: int
    used_date: Optional[str] = ""
    description: Optional[str] = ""
    qty: Optional[float] = 1.0
    unit_price: Optional[int] = 0
    amount: int
    vat_amount: Optional[int] = None
    sort_order: Optional[int] = 0

class ItemUpdate(BaseModel):
    category: Optional[int] = None
    used_date: Optional[str] = None
    description: Optional[str] = None
    qty: Optional[float] = None
    unit_price: Optional[int] = None
    amount: Optional[int] = None
    vat_amount: Optional[int] = None
    sort_order: Optional[int] = None

# --- Helper DB Functions ---
def fetch_site_dict(conn: sqlite3.Connection, site_id: int) -> Optional[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM sites WHERE id = ?", (site_id,))
    row = cur.fetchone()
    if not row:
        return None
    site_data = dict(row)
    cur.execute("SELECT category, amount FROM site_opening WHERE site_id = ?", (site_id,))
    opening = {int(r["category"]): int(r["amount"]) for r in cur.fetchall()}
    for c in range(1, 10):
        opening.setdefault(c, 0)
    site_data["opening"] = opening
    return site_data

# --- Site Endpoints ---
@app.get("/api/sites")
def list_sites(conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM sites ORDER BY id ASC")
    sites = []
    for r in cur.fetchall():
        s = dict(r)
        cur2 = conn.cursor()
        cur2.execute("SELECT category, amount FROM site_opening WHERE site_id = ?", (s["id"],))
        opening = {int(row["category"]): int(row["amount"]) for row in cur2.fetchall()}
        for c in range(1, 10):
            opening.setdefault(c, 0)
        s["opening"] = opening
        sites.append(s)
    return sites

@app.post("/api/sites", status_code=status.HTTP_201_CREATED)
def create_site(payload: SiteCreate, conn: sqlite3.Connection = Depends(get_db)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Site name cannot be empty")

    cur = conn.cursor()
    cur.execute("SELECT id FROM sites WHERE name = ?", (name,))
    if cur.fetchone():
        raise HTTPException(status_code=409, detail=f"Site with name '{name}' already exists")

    cur.execute(
        """INSERT INTO sites (name, company, address, ceo, contract_amount, period, client, safety_budget, safety_manager, site_manager)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, payload.company or "", payload.address or "", payload.ceo or "",
         payload.contract_amount or 0, payload.period or "", payload.client or "",
         payload.safety_budget or 0, payload.safety_manager or "", payload.site_manager or "")
    )
    site_id = cur.lastrowid

    opening = payload.opening or {}
    for c in range(1, 10):
        amt = opening.get(c, 0)
        cur.execute(
            "INSERT INTO site_opening (site_id, category, amount) VALUES (?, ?, ?)",
            (site_id, c, int(amt))
        )
    conn.commit()
    return fetch_site_dict(conn, site_id)

@app.get("/api/sites/{id}")
def get_site(id: int, conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    return site

@app.put("/api/sites/{id}")
def update_site(id: int, payload: SiteUpdate, conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    fields = []
    values = []
    for k, v in _dump_model(payload, exclude_unset=True).items():
        fields.append(f"{k} = ?")
        values.append(v)

    if fields:
        values.append(id)
        cur = conn.cursor()
        cur.execute(f"UPDATE sites SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    return fetch_site_dict(conn, id)

@app.delete("/api/sites/{id}")
def delete_site(id: int, conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    cur = conn.cursor()
    cur.execute("DELETE FROM sites WHERE id = ?", (id,))
    conn.commit()
    return {"ok": True}

@app.put("/api/sites/{id}/opening")
def update_site_opening(id: int, opening: Dict[int, int], conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    cur = conn.cursor()
    for cat_id, amt in opening.items():
        if 1 <= int(cat_id) <= 9:
            cur.execute(
                """INSERT INTO site_opening (site_id, category, amount)
                   VALUES (?, ?, ?)
                   ON CONFLICT(site_id, category) DO UPDATE SET amount = excluded.amount""",
                (id, int(cat_id), int(amt))
            )
    conn.commit()
    return fetch_site_dict(conn, id)["opening"]

# --- Months Endpoints ---
@app.get("/api/sites/{id}/months")
def list_months(id: int, conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    cur = conn.cursor()
    cur.execute("SELECT * FROM months WHERE site_id = ? ORDER BY ym ASC", (id,))
    return [dict(r) for r in cur.fetchall()]

def _delete_month_rows(conn: sqlite3.Connection, month_id: int) -> list[Path]:
    cur = conn.cursor()
    cur.execute("SELECT file_path FROM photos WHERE month_id = ?", (month_id,))
    data_dir = get_data_dir()
    file_paths = []
    for r in cur.fetchall():
        if r["file_path"]:
            file_paths.append(data_dir / r["file_path"])
    cur.execute("DELETE FROM items WHERE month_id = ?", (month_id,))
    cur.execute("DELETE FROM photos WHERE month_id = ?", (month_id,))
    cur.execute("DELETE FROM months WHERE id = ?", (month_id,))
    return file_paths

@app.post("/api/sites/{id}/months", status_code=status.HTTP_201_CREATED)
def create_month(id: int, payload: MonthCreate, conn: sqlite3.Connection = Depends(get_db)):
    site = fetch_site_dict(conn, id)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    ym = payload.ym.strip()
    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", ym):
        raise HTTPException(status_code=400, detail="Invalid ym format. Must be YYYY-MM")

    if payload.copy_from and payload.copy_from.strip() == ym:
        raise HTTPException(status_code=400, detail="copy_from cannot be the same as ym")

    cur = conn.cursor()
    cur.execute("SELECT id FROM months WHERE site_id = ? AND ym = ?", (id, ym))
    existing = cur.fetchone()

    files_to_delete = []
    if existing:
        if not payload.overwrite:
            raise HTTPException(
                status_code=409,
                detail={"msg": f"Month '{ym}' already exists for site {id}", "existing_month_id": existing["id"]}
            )
        files_to_delete = _delete_month_rows(conn, existing["id"])

    progress_rate = 0.0
    copy_month_id = None
    if payload.copy_from:
        copy_ym = payload.copy_from.strip()
        cur.execute("SELECT id, progress_rate FROM months WHERE site_id = ? AND ym = ?", (id, copy_ym))
        prev_row = cur.fetchone()
        if not prev_row:
            raise HTTPException(status_code=400, detail=f"copy_from month '{copy_ym}' not found")
        progress_rate = float(prev_row["progress_rate"])
        copy_month_id = prev_row["id"]

    cur.execute(
        "INSERT INTO months (site_id, ym, progress_rate) VALUES (?, ?, ?)",
        (id, ym, progress_rate)
    )
    month_id = cur.lastrowid

    if payload.copy_items and copy_month_id:
        cur.execute(
            "SELECT category, description, qty, unit_price, amount, vat_amount, sort_order FROM items WHERE month_id = ? ORDER BY sort_order ASC, id ASC",
            (copy_month_id,)
        )
        for it in cur.fetchall():
            cur.execute(
                "INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, vat_amount, sort_order) VALUES (?, ?, '', ?, ?, ?, ?, ?, ?)",
                (
                    month_id,
                    it["category"],
                    it["description"] or "",
                    it["qty"],
                    it["unit_price"],
                    it["amount"],
                    it["vat_amount"],
                    it["sort_order"]
                )
            )

    conn.commit()

    for fp in files_to_delete:
        if fp.exists():
            try:
                fp.unlink()
            except Exception:
                pass

    cur.execute("SELECT * FROM months WHERE id = ?", (month_id,))
    return dict(cur.fetchone())

@app.get("/api/months/{id}")
def get_month(id: int, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM months WHERE id = ?", (id,))
    month_row = cur.fetchone()
    if not month_row:
        raise HTTPException(status_code=404, detail="Month not found")
    month_dict = dict(month_row)

    site_dict = fetch_site_dict(conn, month_dict["site_id"])
    if not site_dict:
        raise HTTPException(status_code=404, detail="Site for month not found")

    site_obj = Site(
        id=site_dict["id"],
        name=site_dict["name"],
        safety_budget=site_dict["safety_budget"],
    )
    opening = site_dict["opening"]

    ym_parts = month_dict["ym"].split("-")
    year = int(ym_parts[0]) if len(ym_parts) > 0 and ym_parts[0].isdigit() else 2026

    # Items for current month (sorted by category -> date -> sort_order -> id)
    cur.execute("SELECT * FROM items WHERE month_id = ? ORDER BY sort_order ASC, id ASC", (id,))
    current_items = sort_items([dict(r) for r in cur.fetchall()], default_year=year)

    # Photos for current month (sorted by kind -> date -> sort_order -> id)
    cur.execute("SELECT * FROM photos WHERE month_id = ? ORDER BY sort_order ASC, id ASC", (id,))
    photos = sort_photos([dict(r) for r in cur.fetchall()], default_year=year)

    # Prior months
    cur.execute(
        "SELECT id FROM months WHERE site_id = ? AND ym < ? ORDER BY ym ASC",
        (month_dict["site_id"], month_dict["ym"])
    )
    prior_month_ids = [r["id"] for r in cur.fetchall()]
    months_before = []
    for pm_id in prior_month_ids:
        cur.execute("SELECT * FROM items WHERE month_id = ?", (pm_id,))
        months_before.append([dict(r) for r in cur.fetchall()])

    gapji = compute_gapji(
        site_obj,
        opening,
        months_before,
        current_items,
        float(month_dict["progress_rate"])
    )

    month_dict["items"] = current_items
    month_dict["photos"] = photos
    month_dict["gapji"] = gapji
    return month_dict

@app.put("/api/months/{id}")
def update_month(id: int, payload: MonthUpdate, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM months WHERE id = ?", (id,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Month not found")

    fields = []
    values = []
    for k, v in _dump_model(payload, exclude_unset=True).items():
        fields.append(f"{k} = ?")
        values.append(v)

    if fields:
        fields.append("updated_at = CURRENT_TIMESTAMP")
        values.append(id)
        cur.execute(f"UPDATE months SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    cur.execute("SELECT * FROM months WHERE id = ?", (id,))
    return dict(cur.fetchone())

@app.delete("/api/months/{id}")
def delete_month(id: int, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM months WHERE id = ?", (id,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Month not found")

    file_paths = _delete_month_rows(conn, id)
    conn.commit()

    for fp in file_paths:
        if fp.exists():
            try:
                fp.unlink()
            except Exception:
                pass

    return {"ok": True}

@app.post("/api/months/{id}/pull-previous")
def pull_previous_month(id: int, payload: PullPreviousRequest, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM months WHERE id = ?", (id,))
    target = cur.fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="Month not found")

    cur.execute(
        "SELECT * FROM months WHERE site_id = ? AND ym < ? ORDER BY ym DESC LIMIT 1",
        (target["site_id"], target["ym"])
    )
    prev = cur.fetchone()
    if not prev:
        raise HTTPException(status_code=404, detail="직전 달이 없습니다")

    if payload.progress:
        cur.execute(
            "UPDATE months SET progress_rate = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (prev["progress_rate"], id)
        )

    copied_count = 0
    if payload.items:
        cur.execute("DELETE FROM items WHERE month_id = ?", (id,))
        cur.execute(
            "SELECT category, description, qty, unit_price, amount, vat_amount, sort_order FROM items WHERE month_id = ? ORDER BY sort_order ASC, id ASC",
            (prev["id"],)
        )
        for it in cur.fetchall():
            cur.execute(
                "INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, vat_amount, sort_order) VALUES (?, ?, '', ?, ?, ?, ?, ?, ?)",
                (
                    id,
                    it["category"],
                    it["description"] or "",
                    it["qty"],
                    it["unit_price"],
                    it["amount"],
                    it["vat_amount"],
                    it["sort_order"]
                )
            )
            copied_count += 1

    conn.commit()
    cur.execute("SELECT * FROM months WHERE id = ?", (id,))
    updated_month = dict(cur.fetchone())
    return {
        "ok": True,
        "copied_items": copied_count,
        "from_ym": prev["ym"],
        "month": updated_month
    }

# --- Items Endpoints ---
@app.post("/api/months/{id}/items", status_code=status.HTTP_201_CREATED)
def create_item(id: int, payload: ItemCreate, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM months WHERE id = ?", (id,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Month not found")

    if not (1 <= payload.category <= 9):
        raise HTTPException(status_code=400, detail="Category must be between 1 and 9")

    cur.execute(
        """INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, vat_amount, sort_order)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (id, payload.category, payload.used_date or "", payload.description or "",
         payload.qty if payload.qty is not None else 1.0,
         payload.unit_price or 0, payload.amount, payload.vat_amount, payload.sort_order or 0)
    )
    item_id = cur.lastrowid
    conn.commit()

    cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    return dict(cur.fetchone())

@app.put("/api/months/{id}/items/{item_id}")
def update_item(id: int, item_id: int, payload: ItemUpdate, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM items WHERE id = ? AND month_id = ?", (item_id, id))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Item not found")

    if payload.category is not None and not (1 <= payload.category <= 9):
        raise HTTPException(status_code=400, detail="Category must be between 1 and 9")

    fields = []
    values = []
    for k, v in _dump_model(payload, exclude_unset=True).items():
        fields.append(f"{k} = ?")
        values.append(v)

    if fields:
        values.extend([item_id, id])
        cur.execute(f"UPDATE items SET {', '.join(fields)} WHERE id = ? AND month_id = ?", values)
        conn.commit()

    cur.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    return dict(cur.fetchone())

@app.delete("/api/months/{id}/items/{item_id}")
def delete_item(id: int, item_id: int, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM items WHERE id = ? AND month_id = ?", (item_id, id))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Item not found")

    cur.execute("DELETE FROM items WHERE id = ? AND month_id = ?", (item_id, id))
    conn.commit()
    return {"ok": True}

@app.get("/api/months/{id}/export")
def export_month_document(
    id: int,
    fmt: str = Query("pdf", pattern="^(pdf|xlsx)$"),
    parts: str = Query("cover,gapji,eulji,photos,evidence"),
    download: bool = Query(False),
    conn: sqlite3.Connection = Depends(get_db)
):
    try:
        ctx = build_context(conn, id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Month not found")

    raw_parts = [p.strip() for p in parts.split(",") if p.strip()]
    default_order = ["cover", "gapji", "eulji", "photos", "evidence"]
    parts_list = [p for p in default_order if p in raw_parts] or raw_parts

    # Make sanitized filename
    proj_clean = re.sub(r'[\r\n\t]+', ' ', ctx["site"].get("name", "")).strip()
    proj_clean = re.sub(r'[\\/*?:"<>|]', "", proj_clean)
    proj_20 = proj_clean[:20].strip()

    ym_parts = ctx["ym"].split("-")
    ym_str = f"{ym_parts[0]}년{int(ym_parts[1]):02d}월" if len(ym_parts) == 2 else ctx["ym"]

    filename = f"산업안전보건관리비_{proj_20}_{ym_str}.{fmt}"
    exports_dir = get_exports_dir()
    out_path = exports_dir / filename

    if fmt == "pdf":
        export_pdf(ctx, out_path, parts_list)
        media_type = "application/pdf"
        disposition = "attachment" if download else "inline"
    else:
        export_xlsx(ctx, out_path, parts_list)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        disposition = "attachment"

    return FileResponse(
        path=str(out_path),
        filename=filename,
        media_type=media_type,
        content_disposition_type=disposition
    )

# --- Photos Endpoints ---
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

class PhotoUpdate(BaseModel):
    location: Optional[str] = None
    taken_date: Optional[str] = None
    content: Optional[str] = None
    amount: Optional[int] = None
    item_id: Optional[int] = None
    rotation: Optional[int] = None
    stamp: Optional[int] = None

class PhotoOrderUpdate(BaseModel):
    kind: str = Field(..., pattern="^(site|evidence)$")
    ids: List[int]

@app.post("/api/months/{id}/photos", status_code=status.HTTP_201_CREATED)
def upload_photos(
    id: int,
    files: List[UploadFile] = File(...),
    kind: str = Form("site"),
    conn: sqlite3.Connection = Depends(get_db)
):
    if kind not in ("site", "evidence"):
        raise HTTPException(status_code=400, detail="kind must be 'site' or 'evidence'")

    cur = conn.cursor()
    cur.execute("SELECT id, site_id, ym FROM months WHERE id = ?", (id,))
    m_row = cur.fetchone()
    if not m_row:
        raise HTTPException(status_code=404, detail="Month not found")

    site_id = m_row["site_id"]
    ym = m_row["ym"]

    # Default location for 'site' photos = previous photo's location in same month & kind
    default_location = ""
    if kind == "site":
        cur.execute(
            "SELECT location FROM photos WHERE month_id = ? AND kind = ? ORDER BY sort_order DESC, id DESC LIMIT 1",
            (id, kind)
        )
        last_row = cur.fetchone()
        if last_row and last_row["location"]:
            default_location = last_row["location"]

    cur.execute(
        "SELECT COALESCE(MAX(sort_order), 0) AS max_order FROM photos WHERE month_id = ? AND kind = ?",
        (id, kind)
    )
    next_order = cur.fetchone()["max_order"] + 1

    data_dir = get_data_dir()
    save_dir = data_dir / "photos" / str(site_id) / ym
    save_dir.mkdir(parents=True, exist_ok=True)

    created = []
    for upload in files:
        orig_name = upload.filename or ""
        ext = Path(orig_name).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail=f"Unsupported image extension: {ext or 'none'}")

        new_filename = f"{uuid.uuid4().hex}{ext}"
        abs_path = save_dir / new_filename
        rel_path = f"photos/{site_id}/{ym}/{new_filename}"

        content_bytes = upload.file.read()
        with open(abs_path, "wb") as f:
            f.write(content_bytes)

        exif_dt, mtime_dt, ctime_dt = extract_metadata(str(abs_path))
        dt = exif_dt or mtime_dt or ctime_dt
        taken_date_str = dt.strftime("%Y.%m.%d") if dt else ""

        stamp_val = 1 if kind == "site" else 0
        cur.execute(
            """INSERT INTO photos (month_id, kind, file_path, location, taken_date, content, amount, item_id, rotation, stamp, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (id, kind, rel_path, default_location, taken_date_str, "", None, None, 0, stamp_val, next_order)
        )
        new_id = cur.lastrowid
        next_order += 1
        cur.execute("SELECT * FROM photos WHERE id = ?", (new_id,))
        created.append(dict(cur.fetchone()))

    conn.commit()
    return created

@app.put("/api/photos/{pid}")
def update_photo(pid: int, payload: PhotoUpdate, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM photos WHERE id = ?", (pid,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Photo not found")

    data = _dump_model(payload, exclude_unset=True)
    if "rotation" in data and data["rotation"] is not None:
        data["rotation"] = int(data["rotation"]) % 360
    if "stamp" in data and data["stamp"] is not None:
        data["stamp"] = 1 if int(data["stamp"]) else 0

    fields = []
    values = []
    for k, v in data.items():
        fields.append(f"{k} = ?")
        values.append(v)

    if fields:
        values.append(pid)
        cur.execute(f"UPDATE photos SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    cur.execute("SELECT * FROM photos WHERE id = ?", (pid,))
    return dict(cur.fetchone())

@app.delete("/api/photos/{pid}")
def delete_photo(pid: int, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT file_path FROM photos WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Photo not found")

    abs_path = get_data_dir() / row["file_path"]
    if abs_path.exists():
        try:
            abs_path.unlink()
        except Exception:
            pass

    cur.execute("DELETE FROM photos WHERE id = ?", (pid,))
    conn.commit()
    return {"ok": True}

@app.put("/api/months/{id}/photos/order")
def reorder_photos(id: int, payload: PhotoOrderUpdate, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM months WHERE id = ?", (id,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Month not found")

    for idx, pid in enumerate(payload.ids, start=1):
        cur.execute(
            "UPDATE photos SET sort_order = ? WHERE id = ? AND month_id = ? AND kind = ?",
            (idx, pid, id, payload.kind)
        )
    conn.commit()
    return {"ok": True}

@app.get("/api/photos/{pid}/image")
def get_photo_image(pid: int, thumb: int = Query(0), conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT file_path, rotation FROM photos WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Photo not found")

    abs_path = get_data_dir() / row["file_path"]
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Image file not found")

    rotation = int(row["rotation"] or 0) % 360
    if thumb == 0 and rotation == 0:
        return FileResponse(str(abs_path))

    with Image.open(abs_path) as img:
        img = ImageOps.exif_transpose(img)
        if rotation != 0:
            img = img.rotate(-rotation, expand=True)
        if thumb == 1:
            img.thumbnail((400, 400), Image.Resampling.LANCZOS)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return Response(content=buf.getvalue(), media_type="image/jpeg")

# --- AI Endpoints (SC-5) ---
class AITestRequest(BaseModel):
    provider_id: Optional[str] = None
    type: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    supports_vision: Optional[bool] = None

class AIApplyLine(BaseModel):
    category: int = Field(..., ge=1, le=9)
    used_date: str = ""
    description: str = ""
    qty: float = 1.0
    unit_price: int = 0
    amount: int = 0

class AIApplyCandidate(BaseModel):
    kind: str = Field(..., pattern="^(receipt|site_photo)$")
    inbox_file: Optional[str] = None
    lines: List[AIApplyLine] = []
    attach_evidence: bool = False
    evidence_date: str = ""
    evidence_amount: Optional[int] = None
    evidence_content: str = ""
    location: str = ""
    taken_date: str = ""
    content: str = ""
    stamp: int = 1

class AIApplyRequest(BaseModel):
    candidates: List[AIApplyCandidate]

@app.get("/api/ai/settings")
def api_get_ai_settings():
    data = get_masked_settings()
    data["fake_mode"] = os.environ.get("SAFETY_AI_FAKE") == "1"
    return data

@app.put("/api/ai/settings")
def api_put_ai_settings(payload: Dict[str, Any]):
    data = save_settings(payload)
    data["fake_mode"] = os.environ.get("SAFETY_AI_FAKE") == "1"
    return data

@app.post("/api/ai/test")
def api_test_ai_connection(payload: AITestRequest):
    cfg = dict(get_provider_config(payload.provider_id))
    if payload.type is not None:
        cfg["type"] = payload.type
    if payload.model is not None:
        cfg["model"] = payload.model
    if payload.base_url is not None:
        cfg["base_url"] = payload.base_url
    if payload.supports_vision is not None:
        cfg["supports_vision"] = payload.supports_vision
    if payload.api_key is not None and not is_masked_key(payload.api_key):
        cfg["api_key"] = payload.api_key

    try:
        provider = build_provider(cfg)
        reply = provider.complete("연결 테스트입니다. OK 만 짧게 응답하세요.", "연결 테스트", images=[])
        return {"ok": True, "reply": reply[:100]}
    except Exception as e:
        return {"ok": False, "error": sanitize_secrets(str(e))}

@app.post("/api/months/{id}/ai/analyze")
def api_ai_analyze(
    id: int,
    files: List[UploadFile] = File(...),
    hint_kind: str = Form("auto"),
    provider_id: Optional[str] = Form(None),
    conn: sqlite3.Connection = Depends(get_db)
):
    cur = conn.cursor()
    cur.execute("SELECT id, ym FROM months WHERE id = ?", (id,))
    m_row = cur.fetchone()
    if not m_row:
        raise HTTPException(status_code=404, detail="Month not found")
    month_ym = m_row["ym"]

    cfg = get_provider_config(provider_id)
    provider = build_provider(cfg)

    inbox_dir = get_data_dir() / "ai_inbox" / str(id)
    inbox_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for upload in files:
        orig_name = Path(upload.filename or "upload.bin").name
        ext = Path(orig_name).suffix.lower()
        safe_base = re.sub(r"[^A-Za-z0-9._\-가-힣]", "_", Path(orig_name).stem)[:40]
        stored_name = f"{uuid.uuid4().hex[:12]}_{safe_base}{ext}"
        stored_path = inbox_dir / stored_name

        raw_bytes = upload.file.read()
        with open(stored_path, "wb") as f:
            f.write(raw_bytes)

        try:
            ingested = ingest_file(stored_path, hint_kind=hint_kind)
            extracted = extract_candidates(provider, ingested, month_ym=month_ym)
            res_result = extracted["result"]
            if hint_kind == "site_photo" and ext in IMAGE_EXTS:
                exif_dt, _, _ = extract_metadata(str(stored_path))
                res_result["taken_date"] = exif_dt.strftime("%Y.%m.%d") if exif_dt else ""
            results.append({
                "ok": True,
                "filename": orig_name,
                "inbox_file": stored_name,
                "is_image": ext in IMAGE_EXTS,
                "result": res_result,
                "warnings": extracted["warnings"],
            })
        except Exception as e:
            results.append({
                "ok": False,
                "filename": orig_name,
                "inbox_file": stored_name,
                "is_image": ext in IMAGE_EXTS,
                "error": sanitize_secrets(str(e)),
            })

    return {
        "month_id": id,
        "ym": month_ym,
        "provider": cfg.get("id", ""),
        "results": results,
    }

@app.get("/api/ai/inbox/{month_id}/{filename}")
def api_get_ai_inbox_file(month_id: int, filename: str):
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    fp = get_data_dir() / "ai_inbox" / str(month_id) / filename
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Inbox file not found")
    if fp.suffix.lower() in IMAGE_EXTS:
        with Image.open(fp) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((320, 320), Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80)
            return Response(content=buf.getvalue(), media_type="image/jpeg")
    return FileResponse(str(fp))

@app.post("/api/months/{id}/ai/apply")
def api_ai_apply(id: int, payload: AIApplyRequest, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT id, site_id, ym FROM months WHERE id = ?", (id,))
    m_row = cur.fetchone()
    if not m_row:
        raise HTTPException(status_code=404, detail="Month not found")
    site_id = m_row["site_id"]
    ym = m_row["ym"]

    data_dir = get_data_dir()
    inbox_dir = data_dir / "ai_inbox" / str(id)
    photos_dir = data_dir / "photos" / str(site_id) / ym
    photos_dir.mkdir(parents=True, exist_ok=True)

    cur.execute("SELECT COALESCE(MAX(sort_order), 0) AS max_o FROM items WHERE month_id = ?", (id,))
    next_item_order = cur.fetchone()["max_o"] + 1
    cur.execute("SELECT COALESCE(MAX(sort_order), 0) AS max_o FROM photos WHERE month_id = ? AND kind = 'site'", (id,))
    next_site_photo_order = cur.fetchone()["max_o"] + 1
    cur.execute("SELECT COALESCE(MAX(sort_order), 0) AS max_o FROM photos WHERE month_id = ? AND kind = 'evidence'", (id,))
    next_ev_photo_order = cur.fetchone()["max_o"] + 1

    created_item_ids: List[int] = []
    created_photo_ids: List[int] = []

    def _copy_inbox_to_photo(inbox_name: Optional[str]) -> Optional[str]:
        if not inbox_name or ".." in inbox_name or "/" in inbox_name or "\\" in inbox_name:
            return None
        src = inbox_dir / inbox_name
        if not src.exists() or src.suffix.lower() not in IMAGE_EXTS:
            return None
        new_fn = f"{uuid.uuid4().hex}{src.suffix.lower()}"
        dst = photos_dir / new_fn
        shutil.copy2(src, dst)
        return f"photos/{site_id}/{ym}/{new_fn}"

    try:
        for cand in payload.candidates:
            if cand.kind == "receipt":
                first_line_item_id = None
                for ln in cand.lines:
                    cur.execute(
                        """INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, vat_amount, sort_order)
                           VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)""",
                        (id, ln.category, ln.used_date, ln.description, ln.qty, ln.unit_price, ln.amount, next_item_order)
                    )
                    new_item_id = cur.lastrowid
                    created_item_ids.append(new_item_id)
                    if first_line_item_id is None:
                        first_line_item_id = new_item_id
                    next_item_order += 1

                if cand.attach_evidence and cand.inbox_file:
                    rel_path = _copy_inbox_to_photo(cand.inbox_file)
                    if rel_path:
                        ev_content = cand.evidence_content.strip()
                        if not ev_content and cand.lines:
                            ev_content = f"{cand.lines[0].description} 구입".strip()
                        cur.execute(
                            """INSERT INTO photos (month_id, kind, file_path, location, taken_date, content, amount, item_id, rotation, stamp, sort_order)
                               VALUES (?, 'evidence', ?, '', ?, ?, ?, ?, 0, 0, ?)""",
                            (id, rel_path, format_photo_date(cand.evidence_date), ev_content, cand.evidence_amount, first_line_item_id, next_ev_photo_order)
                        )
                        created_photo_ids.append(cur.lastrowid)
                        next_ev_photo_order += 1
            elif cand.kind == "site_photo":
                rel_path = _copy_inbox_to_photo(cand.inbox_file)
                if rel_path:
                    cur.execute(
                        """INSERT INTO photos (month_id, kind, file_path, location, taken_date, content, amount, item_id, rotation, stamp, sort_order)
                           VALUES (?, 'site', ?, ?, ?, ?, NULL, NULL, 0, ?, ?)""",
                        (id, rel_path, cand.location, format_photo_date(cand.taken_date), cand.content, 1 if cand.stamp else 0, next_site_photo_order)
                    )
                    created_photo_ids.append(cur.lastrowid)
                    next_site_photo_order += 1

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {"ok": True, "item_ids": created_item_ids, "photo_ids": created_photo_ids}

@app.get("/api/version")
def api_version():
    return {"app": APP_NAME, "version": APP_VERSION}

@app.post("/api/shutdown")
def api_shutdown(request: Request):
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Forbidden: localhost only")
    threading.Timer(0.3, lambda: os._exit(0)).start()
    return {"ok": True}

# --- Static Web UI Mount ---
web_dir = get_app_dir() / "web"
web_dir.mkdir(parents=True, exist_ok=True)

@app.get("/")
def get_index():
    index_file = web_dir / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return FileResponse(str(index_file))

app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8100, reload=False)
