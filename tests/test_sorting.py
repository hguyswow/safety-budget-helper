import io
import pytest
from pathlib import Path
import fitz
from fastapi.testclient import TestClient

from core.sorting import parse_date_key, sort_items, sort_photos
from core.db import init_db
from exporter.context import build_context
from exporter.pdf_doc import export_pdf
import server

def test_parse_date_key():
    # ISO & standard separators
    assert parse_date_key("2026-11-26") == (2026, 11, 26)
    assert parse_date_key("2026.11.20") == (2026, 11, 20)
    assert parse_date_key("2026/11/05") == (2026, 11, 5)
    assert parse_date_key("20261105") == (2026, 11, 5)

    # Without year
    assert parse_date_key("11-20", default_year=2026) == (2026, 11, 20)
    assert parse_date_key("11.20", default_year=2026) == (2026, 11, 20)
    assert parse_date_key("11/20", default_year=2026) == (2026, 11, 20)

    # Korean format
    assert parse_date_key("2026년 11월 20일") == (2026, 11, 20)
    assert parse_date_key("11월 20일", default_year=2026) == (2026, 11, 20)

    # Empty, whitespace, None, invalid
    assert parse_date_key("") == (9999, 99, 99)
    assert parse_date_key("   ") == (9999, 99, 99)
    assert parse_date_key(None) == (9999, 99, 99)
    assert parse_date_key("알수없음") == (9999, 99, 99)

def test_sort_items_and_photos():
    raw_items = [
        {"id": 1, "category": 1, "used_date": "2026-11-26", "sort_order": 1, "desc": "11/26 A"},
        {"id": 2, "category": 1, "used_date": "2026-11-10", "sort_order": 2, "desc": "11/10"},
        {"id": 3, "category": 1, "used_date": "", "sort_order": 3, "desc": "빈날짜"},
        {"id": 4, "category": 1, "used_date": "2026-11-26", "sort_order": 4, "desc": "11/26 B"},
        {"id": 5, "category": 1, "used_date": "2026-11-05", "sort_order": 5, "desc": "11/05"},
        {"id": 6, "category": 2, "used_date": "2026-11-01", "sort_order": 6, "desc": "Cat2 11/01"},
    ]

    sorted_res = sort_items(raw_items, default_year=2026)
    expected_ids = [5, 2, 1, 4, 3, 6]
    assert [it["id"] for it in sorted_res] == expected_ids
    # Cat 1: 11/05 (id 5) -> 11/10 (id 2) -> 11/26 A (id 1) -> 11/26 B (id 4) -> 빈날짜 (id 3)
    # Cat 2: 11/01 (id 6)

    raw_photos = [
        {"id": 1, "kind": "site", "taken_date": "2026.11.20", "sort_order": 1, "desc": "11/20 A"},
        {"id": 2, "kind": "site", "taken_date": "2026.11.02", "sort_order": 2, "desc": "11/02"},
        {"id": 3, "kind": "site", "taken_date": "", "sort_order": 3, "desc": "빈날짜"},
        {"id": 4, "kind": "site", "taken_date": "2026.11.20", "sort_order": 4, "desc": "11/20 B"},
        {"id": 5, "kind": "site", "taken_date": "2026.11.11", "sort_order": 5, "desc": "11/11"},
    ]
    sorted_photos = sort_photos(raw_photos, default_year=2026)
    assert [p["id"] for p in sorted_photos] == [2, 5, 1, 4, 3]

def test_db_integration_sc13(tmp_path, monkeypatch):
    test_db = tmp_path / "test_sc13.db"
    monkeypatch.setenv("SAFETY_DB", str(test_db))
    monkeypatch.setenv("SAFETY_DATA_DIR", str(tmp_path / "data"))
    conn = init_db(test_db)

    cur = conn.cursor()
    cur.execute("INSERT INTO sites (name, safety_budget) VALUES (?, ?)", ("SC13 현장", 50000000))
    site_id = cur.lastrowid
    cur.execute("INSERT INTO months (site_id, ym, progress_rate) VALUES (?, ?, ?)", (site_id, "2026-11", 0.3))
    month_id = cur.lastrowid

    # Insert items with intentionally shuffled sort_order
    # Cat 1
    items_to_insert = [
        (1, "2026-11-26", "항목1_1126A", 1, 10000, 10000, 1),
        (1, "2026-11-10", "항목2_1110", 1, 20000, 20000, 2),
        (1, "", "항목3_빈날짜", 1, 30000, 30000, 3),
        (1, "2026-11-26", "항목4_1126B", 1, 40000, 40000, 4),
        (1, "2026-11-05", "항목5_1105", 1, 50000, 50000, 5),
    ]
    for it in items_to_insert:
        cur.execute(
            """INSERT INTO items (month_id, category, used_date, description, qty, unit_price, amount, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (month_id, it[0], it[1], it[2], it[3], it[4], it[5], it[6])
        )

    # Insert photos with shuffled dates
    # Create a dummy image file
    from PIL import Image
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    img_path = data_dir / "test.jpg"
    img = Image.new("RGB", (100, 100), color="blue")
    img.save(img_path)

    photos_to_insert = [
        ("site", "test.jpg", "2026.11.20", "사진1_1120A", 1),
        ("site", "test.jpg", "2026.11.02", "사진2_1102", 2),
        ("site", "test.jpg", "", "사진3_빈날짜", 3),
        ("site", "test.jpg", "2026.11.20", "사진4_1120B", 4),
        ("site", "test.jpg", "2026.11.11", "사진5_1111", 5),
    ]
    for p in photos_to_insert:
        cur.execute(
            """INSERT INTO photos (month_id, kind, file_path, taken_date, content, sort_order)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (month_id, p[0], p[1], p[2], p[3], p[4])
        )
    conn.commit()

    # 1. Test get_month API response order
    with TestClient(server.app) as client:
        r = client.get(f"/api/months/{month_id}")
        assert r.status_code == 200
        data = r.json()
        item_descs = [it["description"] for it in data["items"]]
        assert item_descs == [
            "항목5_1105",
            "항목2_1110",
            "항목1_1126A",
            "항목4_1126B",
            "항목3_빈날짜",
        ], f"Unexpected item order: {item_descs}"

        photo_contents = [p["content"] for p in data["photos"]]
        assert photo_contents == [
            "사진2_1102",
            "사진5_1111",
            "사진1_1120A",
            "사진4_1120B",
            "사진3_빈날짜",
        ], f"Unexpected photo order: {photo_contents}"

    # 2. Test PDF export text order
    ctx = build_context(conn, month_id)
    pdf_path = tmp_path / "sc13_test.pdf"
    export_pdf(ctx, pdf_path, parts=["cover", "gapji", "eulji", "photos"])
    doc = fitz.open(str(pdf_path))

    # Eulji page is page 2 (0: cover, 1: gapji, 2: eulji)
    eulji_page = doc[2]
    eulji_text = eulji_page.get_text()
    pos_5 = eulji_text.find("항목5_1105")
    pos_2 = eulji_text.find("항목2_1110")
    pos_1 = eulji_text.find("항목1_1126A")
    pos_4 = eulji_text.find("항목4_1126B")
    pos_3 = eulji_text.find("항목3_빈날짜")

    assert pos_5 != -1 and pos_2 != -1 and pos_1 != -1 and pos_4 != -1 and pos_3 != -1
    assert pos_5 < pos_2 < pos_1 < pos_4 < pos_3, f"PDF eulji text not in date order: 5={pos_5}, 2={pos_2}, 1={pos_1}, 4={pos_4}, 3={pos_3}"

    conn.close()
