import io
import sqlite3
from pathlib import Path
import pytest
import fitz
import openpyxl
from PIL import Image
from fastapi.testclient import TestClient

from core.db import init_db
from core.xlsm_import import import_xlsm
from exporter.context import build_context
from exporter.pdf_doc import export_pdf
from exporter.xlsx_doc import export_xlsx
import server


def _make_dummy_image_bytes(color=(255, 0, 0), fmt="JPEG") -> bytes:
    img = Image.new("RGB", (640, 480), color=color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def photo_client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_photos.db"
    test_data = tmp_path / "data"
    monkeypatch.setenv("SAFETY_DB", str(test_db))
    monkeypatch.setenv("SAFETY_DATA_DIR", str(test_data))
    conn = init_db(test_db)
    conn.close()
    with TestClient(server.app) as c:
        yield c, test_data


def test_db_migration_adds_rotation_column(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    # Create legacy photos table without rotation column
    conn.executescript("""
        CREATE TABLE sites (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
        CREATE TABLE months (id INTEGER PRIMARY KEY AUTOINCREMENT, site_id INTEGER NOT NULL, ym TEXT NOT NULL);
        CREATE TABLE photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            file_path TEXT NOT NULL,
            location TEXT DEFAULT '',
            taken_date TEXT DEFAULT '',
            content TEXT DEFAULT '',
            amount INTEGER,
            item_id INTEGER,
            sort_order INTEGER DEFAULT 0
        );
    """)
    conn.close()

    migrated = init_db(db_path)
    cols = [r["name"] for r in migrated.execute("PRAGMA table_info(photos)").fetchall()]
    assert "rotation" in cols
    assert "stamp" in cols
    migrated.close()


def test_photo_crud_order_image_and_month_cleanup(photo_client):
    client, data_dir = photo_client
    site = client.post("/api/sites", json={"name": "사진 테스트 현장"}).json()
    month = client.post(f"/api/sites/{site['id']}/months", json={"ym": "2026-10"}).json()
    month_id = month["id"]

    # Invalid extension -> 400
    r_bad = client.post(
        f"/api/months/{month_id}/photos",
        data={"kind": "site"},
        files=[("files", ("bad.txt", b"hello", "text/plain"))],
    )
    assert r_bad.status_code == 400

    # Upload 2 site photos
    img1 = _make_dummy_image_bytes((255, 0, 0))
    img2 = _make_dummy_image_bytes((0, 255, 0))
    r_up = client.post(
        f"/api/months/{month_id}/photos",
        data={"kind": "site"},
        files=[
            ("files", ("p1.jpg", img1, "image/jpeg")),
            ("files", ("p2.jpg", img2, "image/jpeg")),
        ],
    )
    assert r_up.status_code == 201
    uploaded = r_up.json()
    assert len(uploaded) == 2
    p1_id, p2_id = uploaded[0]["id"], uploaded[1]["id"]
    assert uploaded[0]["stamp"] == 1
    assert uploaded[1]["stamp"] == 1
    assert (data_dir / uploaded[0]["file_path"]).exists()

    # Evidence upload defaults to stamp=0
    r_ev = client.post(
        f"/api/months/{month_id}/photos",
        data={"kind": "evidence"},
        files=[("files", ("ev.jpg", img1, "image/jpeg"))],
    )
    assert r_ev.status_code == 201
    assert r_ev.json()[0]["stamp"] == 0

    # Toggle p1 stamp to 0
    r_st = client.put(f"/api/photos/{p1_id}", json={"stamp": 0})
    assert r_st.status_code == 200
    assert r_st.json()["stamp"] == 0

    # Update p1 location -> upload p3 -> should inherit p1/p2's last location
    r_upd = client.put(
        f"/api/photos/{p1_id}",
        json={"location": "지하 1층", "taken_date": "2026.10.05", "content": "안전난간 설치", "rotation": 90},
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["rotation"] == 90

    # Upload p2 location empty, so let's set p2 location and upload p3
    client.put(f"/api/photos/{p2_id}", json={"location": "지상 2층"})
    r_up3 = client.post(
        f"/api/months/{month_id}/photos",
        data={"kind": "site"},
        files=[("files", ("p3.jpg", _make_dummy_image_bytes((0, 0, 255)), "image/jpeg"))],
    )
    assert r_up3.status_code == 201
    p3 = r_up3.json()[0]
    assert p3["location"] == "지상 2층"

    # Thumbnail & rotated image endpoint
    r_thumb = client.get(f"/api/photos/{p1_id}/image?thumb=1")
    assert r_thumb.status_code == 200
    assert r_thumb.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(r_thumb.content)) as im:
        assert max(im.size) <= 400

    # Reorder photos (when dates are identical, sort_order takes precedence)
    client.put(f"/api/photos/{p2_id}", json={"taken_date": "2026.10.05"})
    client.put(f"/api/photos/{p3['id']}", json={"taken_date": "2026.10.05"})
    r_ord = client.put(
        f"/api/months/{month_id}/photos/order",
        json={"kind": "site", "ids": [p3["id"], p2_id, p1_id]},
    )
    assert r_ord.status_code == 200
    m_detail = client.get(f"/api/months/{month_id}").json()
    ordered_ids = [p["id"] for p in m_detail["photos"] if p["kind"] == "site"]
    assert ordered_ids == [p3["id"], p2_id, p1_id]

    # Delete p1 -> physical file also deleted
    p1_file = data_dir / uploaded[0]["file_path"]
    r_del = client.delete(f"/api/photos/{p1_id}")
    assert r_del.status_code == 200
    assert not p1_file.exists()

    # Delete month -> remaining photo files also cleaned up
    p2_file = data_dir / uploaded[1]["file_path"]
    assert p2_file.exists()
    r_del_m = client.delete(f"/api/months/{month_id}")
    assert r_del_m.status_code == 200
    assert not p2_file.exists()


def test_xlsm_photo_import_and_full_export_17pages_5sheets(tmp_path, monkeypatch):
    xlsm_path = Path("E:/dev/safety cash/산업안전보건관리비(2026년11월).xlsm")
    if not xlsm_path.exists():
        pytest.skip(f"Workbook not found at {xlsm_path}")

    monkeypatch.setenv("SAFETY_DATA_DIR", str(tmp_path / "data"))
    db_path = tmp_path / "test_full_sc3.db"
    conn = init_db(db_path)
    try:
        res = import_xlsm(xlsm_path, conn)
        assert res["site_photos_count"] == 14
        assert res["evidence_photos_count"] == 11

        # Test --photos-only idempotency
        res_po = import_xlsm(xlsm_path, conn, photos_only=True)
        assert res_po["site_photos_count"] == 14
        assert res_po["evidence_photos_count"] == 11

        ctx = build_context(conn, res["month_id"])
        assert len(ctx["site_photos"]) == 14
        assert len(ctx["evidence_photos"]) == 11
        assert all(p["stamp"] == 0 for p in ctx["site_photos"])
        assert all(p["stamp"] == 0 for p in ctx["evidence_photos"])

        # Full PDF: 간지(1) + 갑지(1) + 을지(1) + 공사사진첩(7) + 증빙(6) = 16 pages
        pdf_out = tmp_path / "full_sc3.pdf"
        export_pdf(ctx, pdf_out)
        doc = fitz.open(str(pdf_out))
        assert len(doc) == 16, f"Expected 16 pages, got {len(doc)}"

        # Check order: p1=간지, p2=갑지, p3=을지, p4=사진첩, p11=증빙
        assert "산업안전관리비 사용내역" in doc[0].get_text()
        assert "사용내역서" in doc[1].get_text()
        assert "항목별 사용내역" in doc[2].get_text()
        assert "사  진  대  지" in doc[3].get_text()
        assert "사  진  대  지" in doc[10].get_text()

        # Full XLSX: 5 sheets in exact order: 표지, 갑지, 을지, 공사사진첩, 증빙
        xlsx_out = tmp_path / "full_sc3.xlsx"
        export_xlsx(ctx, xlsx_out)
        wb = openpyxl.load_workbook(str(xlsx_out))
        assert wb.sheetnames == ["표지", "갑지", "을지", "공사사진첩", "증빙"]
    finally:
        conn.close()


def test_stamp_flag_propagates_to_pdf_and_xlsx(tmp_path, monkeypatch):
    import photoboard.pdf_exporter as pb_pdf
    import photoboard.excel_exporter as pb_xlsx

    data_dir = tmp_path / "data"
    monkeypatch.setenv("SAFETY_DATA_DIR", str(data_dir))
    db_path = tmp_path / "test_stamp_prop.db"
    conn = init_db(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO sites (name, safety_budget) VALUES (?, ?)", ("스탬프 테스트", 10000000))
        site_id = cur.lastrowid
        cur.execute("INSERT INTO months (site_id, ym, progress_rate) VALUES (?, ?, ?)", (site_id, "2026-10", 0.1))
        month_id = cur.lastrowid

        photo_dir = data_dir / "photos" / str(site_id) / "2026-10"
        photo_dir.mkdir(parents=True, exist_ok=True)
        for idx, stamp_val in enumerate([1, 0], start=1):
            fname = f"p{idx}.jpg"
            (photo_dir / fname).write_bytes(_make_dummy_image_bytes((100 * idx, 50, 50)))
            cur.execute(
                """INSERT INTO photos (month_id, kind, file_path, location, taken_date, content, rotation, stamp, sort_order)
                   VALUES (?, 'site', ?, ?, '2026.10.05', '내용', 0, ?, ?)""",
                (month_id, f"photos/{site_id}/2026-10/{fname}", f"위치{idx}", stamp_val, idx)
            )
        conn.commit()
        ctx = build_context(conn, month_id)

        pdf_calls = []
        xlsx_calls = []
        orig_pdf_proc = pb_pdf.process_picture
        orig_xlsx_proc = pb_xlsx.process_picture

        def spy_pdf(item, *args, **kwargs):
            pdf_calls.append(item.stamp_enabled)
            return orig_pdf_proc(item, *args, **kwargs)

        def spy_xlsx(item, *args, **kwargs):
            xlsx_calls.append(item.stamp_enabled)
            return orig_xlsx_proc(item, *args, **kwargs)

        monkeypatch.setattr(pb_pdf, "process_picture", spy_pdf)
        monkeypatch.setattr(pb_xlsx, "process_picture", spy_xlsx)

        export_pdf(ctx, tmp_path / "stamp.pdf", parts=["photos"])
        export_xlsx(ctx, tmp_path / "stamp.xlsx", parts=["photos"])

        assert pdf_calls == [True, False]
        assert xlsx_calls == [True, False]
    finally:
        conn.close()
