import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from core.db import init_db, get_connection
import server

@pytest.fixture
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_api.db"
    monkeypatch.setenv("SAFETY_DB", str(test_db))
    # Re-init db for test
    conn = init_db(test_db)
    conn.close()

    with TestClient(server.app) as c:
        yield c

def test_api_site_crud(client):
    # 1. Create site
    site_payload = {
        "name": "인천 물류센터 신축공사",
        "company": "㈜바림종합건설",
        "contract_amount": 5000000000,
        "safety_budget": 50000000,
        "opening": {1: 1000000, 2: 500000}
    }
    r = client.post("/api/sites", json=site_payload)
    assert r.status_code == 201
    site = r.json()
    assert site["id"] is not None
    assert site["name"] == site_payload["name"]
    assert site["opening"]["1"] == 1000000
    assert site["opening"]["2"] == 500000
    assert site["opening"]["3"] == 0

    site_id = site["id"]

    # 2. Get site
    r = client.get(f"/api/sites/{site_id}")
    assert r.status_code == 200
    assert r.json()["company"] == "㈜바림종합건설"

    # 3. Update site
    r = client.put(f"/api/sites/{site_id}", json={"safety_manager": "홍길동"})
    assert r.status_code == 200
    assert r.json()["safety_manager"] == "홍길동"

    # 4. Duplicate site name -> 409
    r_dup = client.post("/api/sites", json=site_payload)
    assert r_dup.status_code == 409

    # 5. Update opening
    r = client.put(f"/api/sites/{site_id}/opening", json={"3": 300000})
    assert r.status_code == 200
    assert r.json()["3"] == 300000

    # 6. List sites
    r = client.get("/api/sites")
    assert r.status_code == 200
    assert len(r.json()) >= 1

def test_api_month_and_items_lifecycle(client):
    # Create site
    site_res = client.post("/api/sites", json={
        "name": "공항 확장공사",
        "safety_budget": 10000000,
        "opening": {1: 1000000}
    }).json()
    site_id = site_res["id"]

    # Invalid ym -> 400
    r_bad = client.post(f"/api/sites/{site_id}/months", json={"ym": "2026-13"})
    assert r_bad.status_code == 400
    r_bad2 = client.post(f"/api/sites/{site_id}/months", json={"ym": "invalid"})
    assert r_bad2.status_code == 400

    # Create M1 (2026-09)
    r_m1 = client.post(f"/api/sites/{site_id}/months", json={"ym": "2026-09"})
    assert r_m1.status_code == 201
    m1 = r_m1.json()
    m1_id = m1["id"]

    # Duplicate ym -> 409
    r_dup = client.post(f"/api/sites/{site_id}/months", json={"ym": "2026-09"})
    assert r_dup.status_code == 409

    # Update progress rate of M1
    client.put(f"/api/months/{m1_id}", json={"progress_rate": 0.15, "written_date": "2026-09-30"})

    # Add item to M1
    r_item1 = client.post(f"/api/months/{m1_id}/items", json={
        "category": 1,
        "description": "9월 안전관리자 급여",
        "qty": 1.0,
        "unit_price": 2000000,
        "amount": 2000000
    })
    assert r_item1.status_code == 201

    # Create M2 with copy_from="2026-09"
    r_m2 = client.post(f"/api/sites/{site_id}/months", json={"ym": "2026-10", "copy_from": "2026-09"})
    assert r_m2.status_code == 201
    m2 = r_m2.json()
    m2_id = m2["id"]
    # Progress rate copied from M1
    assert pytest.approx(m2["progress_rate"], 1e-6) == 0.15

    # But items should NOT be copied
    m2_detail = client.get(f"/api/months/{m2_id}").json()
    assert len(m2_detail["items"]) == 0

    # Add item to M2
    client.post(f"/api/months/{m2_id}/items", json={
        "category": 1,
        "description": "10월 안전관리자 급여",
        "amount": 2000000
    })
    client.post(f"/api/months/{m2_id}/items", json={
        "category": 2,
        "description": "안전난간 설치",
        "amount": 500000
    })

    # Check M2 computed gapji:
    # Cat 1: opening(1,000,000) + M1(2,000,000) = prev 3,000,000; cur = 2,000,000; cum = 5,000,000
    # Cat 2: opening(0) + M1(0) = prev 0; cur = 500,000; cum = 500,000
    m2_after = client.get(f"/api/months/{m2_id}").json()
    gapji = m2_after["gapji"]
    cats = {c["category"]: c for c in gapji["categories"]}

    assert cats[1]["prev"] == 3000000
    assert cats[1]["cur"] == 2000000
    assert cats[1]["cum"] == 5000000

    assert cats[2]["prev"] == 0
    assert cats[2]["cur"] == 500000
    assert cats[2]["cum"] == 500000

    assert gapji["used"] == 5500000
    assert gapji["unused"] == 4500000
    assert pytest.approx(gapji["base_amount"], 1e-3) == 1500000.0

    # Delete M1 item and check M2 prev updates automatically
    m1_items = client.get(f"/api/months/{m1_id}").json()["items"]
    item_to_delete = m1_items[0]["id"]
    client.delete(f"/api/months/{m1_id}/items/{item_to_delete}")

    m2_recalc = client.get(f"/api/months/{m2_id}").json()["gapji"]
    cats_recalc = {c["category"]: c for c in m2_recalc["categories"]}
    # Now Cat 1 prev is just opening 1,000,000
    assert cats_recalc[1]["prev"] == 1000000
    assert cats_recalc[1]["cum"] == 3000000

    # Delete site cascades months & items
    client.delete(f"/api/sites/{site_id}")
    assert client.get(f"/api/sites/{site_id}").status_code == 404
    assert client.get(f"/api/months/{m1_id}").status_code == 404

def test_api_delete_month(client):
    # Create site
    site = client.post("/api/sites", json={"name": "삭제 테스트 현장"}).json()
    site_id = site["id"]

    # Create month
    month = client.post(f"/api/sites/{site_id}/months", json={"ym": "2026-10"}).json()
    month_id = month["id"]

    # Add item
    client.post(f"/api/months/{month_id}/items", json={"category": 1, "description": "항목1", "amount": 10000})

    # Delete month
    r_del = client.delete(f"/api/months/{month_id}")
    assert r_del.status_code == 200
    assert r_del.json() == {"ok": True}

    # Month not found
    assert client.get(f"/api/months/{month_id}").status_code == 404

    # Delete again -> 404
    assert client.delete(f"/api/months/{month_id}").status_code == 404

def test_api_static_mount(client):
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "산업안전보건관리비" in r_root.text

    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    assert "GAPJI_CATEGORIES" in r_js.text

    r_css = client.get("/static/style.css")
    assert r_css.status_code == 200


def test_api_version_and_shutdown_localhost_only(client, monkeypatch):
    r_ver = client.get("/api/version")
    assert r_ver.status_code == 200
    assert r_ver.json()["app"] == "safety-cash"
    assert r_ver.json()["version"] == "0.1.0"

    # Simulate remote client -> 403
    from starlette.requests import Request
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/shutdown",
        "headers": [],
        "client": ("10.0.0.5", 12345),
    }
    req = Request(scope)
    with pytest.raises(server.HTTPException) as exc:
        server.api_shutdown(req)
    assert exc.value.status_code == 403
