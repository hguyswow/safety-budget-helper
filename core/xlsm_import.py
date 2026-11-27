import os
import re
import sys
import uuid
import datetime
import sqlite3
from pathlib import Path
from typing import Optional, Union, Dict, Any

from openpyxl.reader.excel import ExcelReader
# Bypass openpyxl custom.xml missing attribute bug
ExcelReader.read_custom = lambda self: None
import openpyxl

from core.db import init_db, get_connection, get_data_dir

def parse_manager_names(text: Optional[str]) -> tuple[str, str]:
    if not text:
        return "", ""
    safety_mgr = ""
    site_mgr = ""
    # Example: "           안전관리자   홍  길  동 (서 명 또는 인)          \n\n           현장소장     김  철  수 (서 명 또는 인)"
    m_safe = re.search(r"안전관리자\s+([^\s\(]+(?:\s+[^\s\(]+)*?)(?:\s*\(|$)", text)
    if m_safe:
        safety_mgr = re.sub(r"\s+", " ", m_safe.group(1)).strip()
    m_site = re.search(r"현장소장\s+([^\s\(]+(?:\s+[^\s\(]+)*?)(?:\s*\(|$)", text)
    if m_site:
        site_mgr = re.sub(r"\s+", " ", m_site.group(1)).strip()
    return safety_mgr, site_mgr

def parse_written_date(val: Any) -> str:
    if isinstance(val, (datetime.date, datetime.datetime)):
        return val.strftime("%Y-%m-%d")
    if not val:
        return "2026-10-31"
    text = str(val).strip()
    m = re.search(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return text

def _format_photo_date_val(val: Any) -> str:
    if isinstance(val, (datetime.date, datetime.datetime)):
        return val.strftime("%Y.%m.%d")
    if not val:
        return ""
    s = str(val).strip()
    m = re.match(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}.{int(m.group(2)):02d}.{int(m.group(3)):02d}"
    return s

def import_xlsm_photos(wb, conn: sqlite3.Connection, site_id: int, month_id: int, ym: str) -> Dict[str, int]:
    cur = conn.cursor()
    data_dir = get_data_dir()
    save_dir = data_dir / "photos" / str(site_id) / ym
    save_dir.mkdir(parents=True, exist_ok=True)

    counts = {"site": 0, "evidence": 0}
    sheet_map = [("공사사진첩", "site"), ("증빙", "evidence")]

    for sheet_name, kind in sheet_map:
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        imgs = list(getattr(ws, "_images", []))
        # Sort top-to-bottom by anchor row
        imgs.sort(key=lambda im: im.anchor._from.row if hasattr(im.anchor, "_from") else 0)

        for idx, im in enumerate(imgs, start=1):
            r0 = im.anchor._from.row if hasattr(im.anchor, "_from") else 0
            # Locate metadata row (normally r0 + 10 in 1-based indexing)
            meta_r = r0 + 10
            for candidate in (r0 + 10, r0 + 9, r0 + 11, r0 + 8, r0 + 12):
                if candidate < 1:
                    continue
                v1 = str(ws.cell(candidate, 1).value or "")
                if ("위" in v1 and "치" in v1) or ("거" in v1 and "일" in v1):
                    meta_r = candidate
                    break

            if kind == "site":
                location = str(ws.cell(meta_r, 3).value or "").strip()
                taken_date = _format_photo_date_val(ws.cell(meta_r, 7).value)
                content = str(ws.cell(meta_r + 1, 3).value or "").strip()
                amount = None
            else:
                location = ""
                taken_date = _format_photo_date_val(ws.cell(meta_r, 3).value)
                raw_amt = ws.cell(meta_r, 7).value
                amount = None
                if raw_amt is not None and str(raw_amt).strip() != "":
                    try:
                        amount = int(round(float(str(raw_amt).replace(",", "").replace("₩", "").strip())))
                    except (ValueError, TypeError):
                        amount = None
                content = str(ws.cell(meta_r + 1, 3).value or "").strip()

            img_fmt = (getattr(im, "format", None) or "png").lower()
            ext = ".jpg" if img_fmt in ("jpeg", "jpg") else f".{img_fmt}"
            new_filename = f"{uuid.uuid4().hex}{ext}"
            abs_path = save_dir / new_filename
            rel_path = f"photos/{site_id}/{ym}/{new_filename}"

            img_bytes = im._data()
            with open(abs_path, "wb") as f:
                f.write(img_bytes)

            cur.execute(
                """INSERT INTO photos (month_id, kind, file_path, location, taken_date, content, amount, item_id, rotation, stamp, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 0, 0, ?)""",
                (month_id, kind, rel_path, location, taken_date, content, amount, idx)
            )
            counts[kind] += 1

    return counts

def import_xlsm(file_path: Union[str, Path], conn: sqlite3.Connection, photos_only: bool = False) -> Dict[str, Any]:
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Workbook not found: {file_path}")

    wb = openpyxl.load_workbook(str(file_path), data_only=True)
    if "갑지" not in wb.sheetnames or "을지" not in wb.sheetnames:
        raise ValueError("Workbook must contain '갑지' and '을지' sheets.")

    gapji = wb["갑지"]
    company = str(gapji.cell(2, 2).value or "").strip()
    name = str(gapji.cell(2, 4).value or "").strip()
    address = str(gapji.cell(3, 2).value or "").strip()
    ceo = str(gapji.cell(3, 4).value or "").strip()

    raw_contract = gapji.cell(4, 2).value
    contract_amount = int(round(float(raw_contract))) if raw_contract is not None else 0
    period = str(gapji.cell(4, 4).value or "").strip()
    client = str(gapji.cell(5, 2).value or "").strip()

    raw_progress = gapji.cell(5, 4).value
    progress_rate = float(raw_progress) if raw_progress is not None else 0.0

    raw_budget = gapji.cell(6, 2).value
    safety_budget = int(round(float(raw_budget))) if raw_budget is not None else 0

    written_date = parse_written_date(gapji.cell(24, 1).value)
    safety_manager, site_manager = parse_manager_names(gapji.cell(25, 1).value)

    # Opening amounts from col 3 (C12~C20)
    opening = {}
    for c in range(1, 10):
        val = gapji.cell(11 + c, 3).value
        opening[c] = int(round(float(val))) if val is not None else 0

    cur = conn.cursor()
    ym = "2026-10"

    if photos_only:
        cur.execute("SELECT id FROM sites WHERE name = ?", (name,))
        s_row = cur.fetchone()
        if not s_row:
            raise ValueError(f"Site with name '{name}' not found for --photos-only.")
        site_id = s_row["id"]
        cur.execute("SELECT id FROM months WHERE site_id = ? AND ym = ?", (site_id, ym))
        m_row = cur.fetchone()
        if not m_row:
            raise ValueError(f"Month '{ym}' not found for site '{name}'.")
        month_id = m_row["id"]
        # Clear existing photos for this month to avoid duplicates
        cur.execute("SELECT file_path FROM photos WHERE month_id = ?", (month_id,))
        data_dir = get_data_dir()
        for pr in cur.fetchall():
            fp = data_dir / pr["file_path"]
            if fp.exists():
                try:
                    fp.unlink()
                except Exception:
                    pass
        cur.execute("DELETE FROM photos WHERE month_id = ?", (month_id,))
        photo_counts = import_xlsm_photos(wb, conn, site_id, month_id, ym)
        conn.commit()
        return {
            "site_id": site_id,
            "site_name": name,
            "month_id": month_id,
            "ym": ym,
            "items_count": 0,
            "site_photos_count": photo_counts["site"],
            "evidence_photos_count": photo_counts["evidence"],
        }

    cur.execute("SELECT id FROM sites WHERE name = ?", (name,))
    row = cur.fetchone()
    if row:
        raise ValueError(f"Site with name '{name}' already exists.")

    cur.execute(
        """INSERT INTO sites (name, company, address, ceo, contract_amount, period, client, safety_budget, safety_manager, site_manager)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, company, address, ceo, contract_amount, period, client, safety_budget, safety_manager, site_manager)
    )
    site_id = cur.lastrowid

    for cat_id, amt in opening.items():
        cur.execute(
            "INSERT INTO site_opening (site_id, category, amount) VALUES (?, ?, ?)",
            (site_id, cat_id, amt)
        )

    # 10월 month insertion
    cur.execute(
        """INSERT INTO months (site_id, ym, progress_rate, written_date)
           VALUES (?, ?, ?, ?)""",
        (site_id, ym, progress_rate, written_date)
    )
    month_id = cur.lastrowid

    # Parse 을지
    eulji = wb["을지"]
    current_cat: Optional[int] = None
    items_count = 0
    sort_order = 0

    for r in range(3, 44):
        col_a = eulji.cell(r, 1).value
        col_b = eulji.cell(r, 2).value
        col_c = eulji.cell(r, 3).value
        col_d = eulji.cell(r, 4).value
        col_e = eulji.cell(r, 5).value
        col_f = eulji.cell(r, 6).value

        if col_a:
            m = re.match(r"^\s*([1-9])\.", str(col_a))
            if m:
                current_cat = int(m.group(1))

        desc = str(col_c).strip() if col_c is not None and str(col_c).strip() else None
        amt = None
        if col_f is not None:
            try:
                amt = int(round(float(col_f)))
            except (ValueError, TypeError):
                amt = None

        if desc and amt and amt > 0 and current_cat:
            dt_str = ""
            if isinstance(col_b, (datetime.date, datetime.datetime)):
                dt_str = col_b.strftime("%Y-%m-%d")
            elif col_b:
                dt_str = str(col_b).strip()

            qty = float(col_d) if col_d is not None else 1.0
            unit_price = int(round(float(col_e))) if col_e is not None else amt

            sort_order += 1
            cur.execute(
                """INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, vat_amount, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)""",
                (month_id, current_cat, dt_str, desc, qty, unit_price, amt, sort_order)
            )
            items_count += 1

    photo_counts = import_xlsm_photos(wb, conn, site_id, month_id, ym)
    conn.commit()
    return {
        "site_id": site_id,
        "site_name": name,
        "month_id": month_id,
        "ym": ym,
        "items_count": items_count,
        "site_photos_count": photo_counts["site"],
        "evidence_photos_count": photo_counts["evidence"],
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m core.xlsm_import <xlsm_path> [--db <db_path>] [--photos-only]")
        sys.exit(1)

    xlsm_path = sys.argv[1]
    db_target = None
    if "--db" in sys.argv:
        idx = sys.argv.index("--db")
        if idx + 1 < len(sys.argv):
            db_target = sys.argv[idx + 1]
    photos_only_flag = "--photos-only" in sys.argv

    conn = init_db(db_target)
    try:
        res = import_xlsm(xlsm_path, conn, photos_only=photos_only_flag)
        print("Import successful:", res)
    finally:
        conn.close()
