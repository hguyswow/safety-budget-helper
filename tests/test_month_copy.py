import pytest
from fastapi.testclient import TestClient
from PIL import Image

from server import app
from core.db import init_db
from core.paths import get_data_dir


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_copy.db"
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SAFETY_DB", str(db_path))
    monkeypatch.setenv("SAFETY_DATA_DIR", str(data_dir))
    init_db(db_path)
    with TestClient(app) as c:
        yield c


def test_month_duplicate_409(client):
    """① 중복 생성 409 및 detail 구조 검증"""
    s = client.post("/api/sites", json={"name": "현장A", "safety_budget": 10000000}).json()
    sid = s["id"]

    r1 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-10"})
    assert r1.status_code == 201
    m1_id = r1.json()["id"]

    r2 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-10"})
    assert r2.status_code == 409
    detail = r2.json()["detail"]
    assert detail["existing_month_id"] == m1_id


def test_month_overwrite_true(client):
    """② overwrite=True -> 기존 달 id의 items/photos 사라지고 새 달 생성, 사진 파일 물리 삭제"""
    s = client.post("/api/sites", json={"name": "현장B", "safety_budget": 10000000}).json()
    sid = s["id"]

    # 1. 2026-10 생성 후 항목 및 사진 추가
    m1 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-10"}).json()
    m1_id = m1["id"]

    client.post(f"/api/months/{m1_id}/items", json={
        "category": 1, "description": "안전모", "qty": 10, "unit_price": 5000, "amount": 50000
    })

    # 사진 생성 (물리 파일 포함)
    data_dir = get_data_dir()
    photo_file = data_dir / "photos" / str(m1_id) / "test.png"
    photo_file.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (100, 100), (255, 0, 0)).save(photo_file)
    assert photo_file.exists()

    # DB에 photo row 직접 추가하거나 임의 등록
    # 서버 get_db 연결 활용
    from core.db import get_connection
    conn = get_connection()
    conn.execute(
        "INSERT INTO photos (month_id, kind, file_path) VALUES (?, ?, ?)",
        (m1_id, "site", f"photos/{m1_id}/test.png")
    )
    conn.commit()
    conn.close()

    # 2. overwrite=True 로 다시 2026-10 생성
    r_over = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-10", "overwrite": True})
    assert r_over.status_code == 201
    m_new = r_over.json()
    assert m_new["id"] != m1_id

    # 이전 달 items/photos 조회
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM items WHERE month_id = ?", (m1_id,))
    assert cur.fetchone()[0] == 0
    cur.execute("SELECT COUNT(*) FROM photos WHERE month_id = ?", (m1_id,))
    assert cur.fetchone()[0] == 0
    conn.close()

    # 물리 파일 삭제 확인
    assert not photo_file.exists()


def test_month_copy_items_true(client):
    """③ copy_items=True -> 항목 수·금액 합계 원본과 같음, used_date 모두 ''"""
    s = client.post("/api/sites", json={"name": "현장C", "safety_budget": 10000000}).json()
    sid = s["id"]

    # 원본 2026-10
    m10 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-10"}).json()
    client.put(f"/api/months/{m10['id']}", json={"progress_rate": 0.35})
    client.post(f"/api/months/{m10['id']}/items", json={
        "category": 1, "used_date": "2026-10-05", "description": "안전모", "qty": 10, "unit_price": 5000, "amount": 50000
    })
    client.post(f"/api/months/{m10['id']}/items", json={
        "category": 2, "used_date": "2026-10-12", "description": "난간대", "qty": 5, "unit_price": 20000, "amount": 100000
    })

    # 복사하여 2026-11 생성
    m11 = client.post(f"/api/sites/{sid}/months", json={
        "ym": "2026-11",
        "copy_from": "2026-10",
        "copy_items": True
    }).json()

    assert m11["progress_rate"] == 0.35
    m11_detail = client.get(f"/api/months/{m11['id']}").json()
    items = m11_detail["items"]
    assert len(items) == 2
    assert sum(it["amount"] for it in items) == 150000
    assert all(it["used_date"] == "" for it in items)
    assert items[0]["description"] == "안전모"
    assert items[1]["description"] == "난간대"


def test_invalid_copy_from_400(client):
    """④ 없는 copy_from 또는 ym과 동일한 copy_from 400"""
    s = client.post("/api/sites", json={"name": "현장D", "safety_budget": 10000000}).json()
    sid = s["id"]

    # 없는 copy_from
    r1 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-11", "copy_from": "2026-05"})
    assert r1.status_code == 400

    # ym과 동일한 copy_from
    r2 = client.post(f"/api/sites/{sid}/months", json={"ym": "2026-11", "copy_from": "2026-11"})
    assert r2.status_code == 400


def test_pull_previous_month(client):
    """⑤ pull-previous progress/items 동작, 직전 달 없으면 404, 다른 현장 무영향"""
    s1 = client.post("/api/sites", json={"name": "현장E1", "safety_budget": 10000000}).json()
    s2 = client.post("/api/sites", json={"name": "현장E2", "safety_budget": 10000000}).json()

    # 현장E1 2026-08 (과거 달1), 2026-09 (직전 달2)
    m8 = client.post(f"/api/sites/{s1['id']}/months", json={"ym": "2026-08"}).json()
    client.put(f"/api/months/{m8['id']}", json={"progress_rate": 0.10})

    m9 = client.post(f"/api/sites/{s1['id']}/months", json={"ym": "2026-09"}).json()
    client.put(f"/api/months/{m9['id']}", json={"progress_rate": 0.25})
    client.post(f"/api/months/{m9['id']}/items", json={
        "category": 3, "used_date": "2026-09-01", "description": "현수막", "qty": 2, "unit_price": 30000, "amount": 60000
    })

    # 현장E2 2026-09 (다른 현장 달)
    m9_s2 = client.post(f"/api/sites/{s2['id']}/months", json={"ym": "2026-09"}).json()
    client.put(f"/api/months/{m9_s2['id']}", json={"progress_rate": 0.99})

    # 현장E1 2026-10 (현재 대상)
    m10 = client.post(f"/api/sites/{s1['id']}/months", json={"ym": "2026-10"}).json()
    # 기존에 다른 항목이 하나 있었음
    client.post(f"/api/months/{m10['id']}/items", json={
        "category": 1, "description": "임시항목", "qty": 1, "unit_price": 1000, "amount": 1000
    })

    # pull-previous 실행 (progress=True, items=True)
    r_pull = client.post(f"/api/months/{m10['id']}/pull-previous", json={"progress": True, "items": True})
    assert r_pull.status_code == 200
    res = r_pull.json()
    assert res["ok"] is True
    assert res["from_ym"] == "2026-09"
    assert res["copied_items"] == 1

    # m10 확인
    m10_detail = client.get(f"/api/months/{m10['id']}").json()
    assert m10_detail["progress_rate"] == 0.25
    assert len(m10_detail["items"]) == 1
    assert m10_detail["items"][0]["description"] == "현수막"
    assert m10_detail["items"][0]["used_date"] == ""

    # 현장E2는 전혀 영향 없음
    m9_s2_detail = client.get(f"/api/months/{m9_s2['id']}").json()
    assert m9_s2_detail["progress_rate"] == 0.99

    # 직전 달이 없는 m8에서 pull-previous 호출 시 404
    r_no_prev = client.post(f"/api/months/{m8['id']}/pull-previous", json={"progress": True, "items": True})
    assert r_no_prev.status_code == 404
