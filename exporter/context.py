import re
import datetime
import calendar
import sqlite3
from typing import Dict, Any, List

from core.db import get_data_dir
from core.models import Site, Item
from core.calc import compute_gapji
from core.sorting import sort_items, sort_photos
from core.categories import CATEGORIES
from photoboard.models import PictureItem, StampConfig

def format_photo_date(date_str: str) -> str:
    if not date_str:
        return ""
    s = str(date_str).strip()
    m = re.match(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$", s)
    if m:
        return f"{int(m.group(1)):04d}.{int(m.group(2)):02d}.{int(m.group(3)):02d}"
    return s

def build_photoboard_items(photo_rows: List[Dict[str, Any]], kind: str):
    data_dir = get_data_dir()
    items = []
    if kind == "site":
        for r in photo_rows:
            stamp_val = r.get("stamp")
            stamp_on = True if stamp_val is None else bool(int(stamp_val))
            stamp_cfg = StampConfig(
                enabled=stamp_on,
                show_project=False,
                show_work_type=False,
                show_location=True,
                show_content=False,
                show_date=True,
            )
            abs_path = str(data_dir / r["file_path"])
            items.append(PictureItem(
                image_path=abs_path,
                location=r.get("location") or "",
                date_str=format_photo_date(r.get("taken_date") or ""),
                content=r.get("content") or "",
                rotation=int(r.get("rotation") or 0),
                stamp_enabled=stamp_on,
                stamp_config=stamp_cfg,
            ))
        table_config = {
            "fields": [
                {"key": "location", "label": "위    치", "enabled": True},
                {"key": "date_str", "label": "촬 영 일 자", "enabled": True},
                {"key": "content", "label": "내       용", "enabled": True},
            ]
        }
    else:
        stamp_cfg = StampConfig(enabled=False)
        for r in photo_rows:
            abs_path = str(data_dir / r["file_path"])
            amt = r.get("amount")
            amt_str = f"₩{int(amt):,}" if amt is not None else ""
            items.append(PictureItem(
                image_path=abs_path,
                custom1=format_photo_date(r.get("taken_date") or ""),
                custom2=amt_str,
                content=r.get("content") or "",
                rotation=int(r.get("rotation") or 0),
                stamp_enabled=False,
                stamp_config=stamp_cfg,
            ))
        table_config = {
            "fields": [
                {"key": "custom1", "label": "거 래 일 자", "enabled": True},
                {"key": "custom2", "label": "금    액", "enabled": True},
                {"key": "content", "label": "내       용", "enabled": True},
            ]
        }
    return items, table_config

def format_ym_korean(ym: str) -> str:
    parts = ym.split("-")
    if len(parts) == 2:
        return f"{int(parts[0])}년 {int(parts[1]):02d}월"
    return ym

def format_written_date_korean(written_date: str) -> str:
    if not written_date:
        return ""
    # Try YYYY-MM-DD
    parts = written_date.split("-")
    if len(parts) == 3:
        try:
            return f"{int(parts[0])} 년   {int(parts[1])}월   {int(parts[2])}일"
        except ValueError:
            pass
    return written_date

def format_item_date(date_str: str) -> str:
    if not date_str:
        return ""
    # If YYYY-MM-DD, format as "M월 D일"
    parts = date_str.split("-")
    if len(parts) == 3:
        try:
            return f"{int(parts[1])}월 {int(parts[2])}일"
        except ValueError:
            pass
    return date_str

def build_context(conn: sqlite3.Connection, month_id: int) -> Dict[str, Any]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM months WHERE id = ?", (month_id,))
    month_row = cur.fetchone()
    if not month_row:
        raise ValueError(f"Month with id {month_id} not found")
    month_data = dict(month_row)

    cur.execute("SELECT * FROM sites WHERE id = ?", (month_data["site_id"],))
    site_row = cur.fetchone()
    if not site_row:
        raise ValueError(f"Site with id {month_data['site_id']} not found")
    site_data = dict(site_row)

    # Opening amounts
    cur.execute("SELECT category, amount FROM site_opening WHERE site_id = ? ORDER BY category ASC", (site_data["id"],))
    opening = {int(r["category"]): int(r["amount"]) for r in cur.fetchall()}
    for c in range(1, 10):
        opening.setdefault(c, 0)

    # Prior months
    cur.execute(
        "SELECT id FROM months WHERE site_id = ? AND ym < ? ORDER BY ym ASC",
        (site_data["id"], month_data["ym"])
    )
    prior_ids = [r["id"] for r in cur.fetchall()]
    months_before = []
    for pid in prior_ids:
        cur.execute("SELECT * FROM items WHERE month_id = ?", (pid,))
        months_before.append([dict(r) for r in cur.fetchall()])

    # Parse year and month
    ym_parts = month_data["ym"].split("-")
    year = int(ym_parts[0]) if len(ym_parts) > 0 and ym_parts[0].isdigit() else 2026
    month = int(ym_parts[1]) if len(ym_parts) > 1 and ym_parts[1].isdigit() else 10
    last_day = calendar.monthrange(year, month)[1]

    # Current items (sorted by category -> date -> sort_order -> id)
    cur.execute("SELECT * FROM items WHERE month_id = ? ORDER BY sort_order ASC, id ASC", (month_id,))
    current_items = sort_items([dict(r) for r in cur.fetchall()], default_year=year)

    # Photos (sorted by kind -> date -> sort_order -> id)
    cur.execute("SELECT * FROM photos WHERE month_id = ? ORDER BY sort_order ASC, id ASC", (month_id,))
    all_photos = sort_photos([dict(r) for r in cur.fetchall()], default_year=year)
    site_photos = [p for p in all_photos if p.get("kind") == "site"]
    evidence_photos = [p for p in all_photos if p.get("kind") == "evidence"]

    site_obj = Site(
        id=site_data["id"],
        name=site_data["name"],
        safety_budget=site_data["safety_budget"]
    )

    gapji = compute_gapji(
        site=site_obj,
        opening=opening,
        months_before=months_before,
        current_items=current_items,
        progress_rate=float(month_data["progress_rate"])
    )

    items_by_category: Dict[int, List[Dict[str, Any]]] = {c: [] for c in range(1, 10)}
    for it in current_items:
        cat = int(it.get("category", 0))
        if cat in items_by_category:
            it_copy = dict(it)
            it_copy["display_date"] = format_item_date(it_copy.get("used_date", ""))
            items_by_category[cat].append(it_copy)

    single_line_name = re.sub(r"\s+", " ", site_data["name"]).strip()

    written_date_val = month_data.get("written_date", "")
    written_date_ko = format_written_date_korean(written_date_val) if written_date_val else f"{year} 년   {month}월   {last_day}일"

    return {
        "site": site_data,
        "month": month_data,
        "year": year,
        "month_num": month,
        "last_day": last_day,
        "ym": month_data["ym"],
        "ym_ko": format_ym_korean(month_data["ym"]),
        "written_date_ko": written_date_ko,
        "project_name": site_data["name"],
        "project_name_single_line": single_line_name,
        "opening": opening,
        "gapji": gapji,
        "items": current_items,
        "items_by_category": items_by_category,
        "total_items_amount": sum(int(it["amount"]) for it in current_items),
        "site_photos": site_photos,
        "evidence_photos": evidence_photos,
    }
