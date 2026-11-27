import io
import json
from pathlib import Path
import pytest
from PIL import Image
from fastapi.testclient import TestClient

from core.db import init_db
from ai.providers import FakeProvider, AIProviderError, GeminiProvider
from ai.ingest import ingest_file
from ai.extract import extract_candidates
from ai.settings import load_settings, get_masked_settings, save_settings
import server


def _dummy_img_bytes() -> bytes:
    img = Image.new("RGB", (200, 150), color=(20, 120, 220))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def ai_client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_ai.db"
    test_data = tmp_path / "data"
    monkeypatch.setenv("SAFETY_DB", str(test_db))
    monkeypatch.setenv("SAFETY_DATA_DIR", str(test_data))
    monkeypatch.setenv("SAFETY_AI_FAKE", "1")
    conn = init_db(test_db)
    conn.close()
    with TestClient(server.app) as c:
        yield c, test_data


def test_ai_settings_key_masking_and_preservation(tmp_path, monkeypatch):
    test_data = tmp_path / "data"
    monkeypatch.setenv("SAFETY_DATA_DIR", str(test_data))
    monkeypatch.delenv("SAFETY_AI_FAKE", raising=False)

    settings = get_masked_settings()
    assert settings["default_provider"] == "gemini"
    for p in settings["providers"]:
        if p["id"] == "gemini":
            p["api_key"] = "AIzaSySecretKey987654"

    saved_masked = save_settings(settings)
    gem = next(p for p in saved_masked["providers"] if p["id"] == "gemini")
    assert gem["api_key"] == "****7654"
    assert "AIzaSySecretKey987654" not in json.dumps(saved_masked)

    # Re-saving masked value preserves original key
    saved_again = save_settings(saved_masked)
    raw_loaded = load_settings()
    gem_raw = next(p for p in raw_loaded["providers"] if p["id"] == "gemini")
    assert gem_raw["api_key"] == "AIzaSySecretKey987654"


def test_extract_code_fence_retry_math_and_date_warnings(tmp_path, monkeypatch):
    monkeypatch.setenv("SAFETY_DATA_DIR", str(tmp_path / "data"))
    img_path = tmp_path / "receipt.jpg"
    img_path.write_bytes(_dummy_img_bytes())
    ingested = ingest_file(img_path, hint_kind="receipt")

    # 1st response invalid JSON -> retry -> 2nd response valid JSON wrapped in code fences with math/date warnings
    fenced_valid = """```json
{
  "kind": "receipt",
  "vendor": "안전마트",
  "date": "2026-09-25",
  "total_with_vat": 200000,
  "lines": [
    {"description": "안전화", "qty": 2, "unit_price": 50000, "supply_amount": 110000, "category": 3, "confidence": 0.9}
  ],
  "notes": ""
}
```"""
    fp = FakeProvider(
        config={"id": "gemini", "name": "Gemini", "model": "gemini-2.5-flash", "api_key": "SECRET_TEST_KEY_1234", "supports_vision": True},
        responses=["not valid json {{{", fenced_valid],
    )
    out = extract_candidates(fp, ingested, month_ym="2026-10")
    assert len(fp.calls) == 2
    assert out["result"]["kind"] == "receipt"
    assert any("2026-10" in w for w in out["warnings"])
    assert any("1.1" in w for w in out["warnings"])
    assert out["result"]["lines"][0]["warnings"] == ["수량×단가 ≠ 공급가"]

    # Verify log file has sha256 metadata, no base64, and no API key
    log_files = list((tmp_path / "data" / "ai_logs").glob("*.jsonl"))
    assert len(log_files) == 1
    log_text = log_files[0].read_text(encoding="utf-8")
    assert "SECRET_TEST_KEY_1234" not in log_text
    assert "sha256" in log_text


def test_non_vision_provider_blocks_images(tmp_path):
    img_path = tmp_path / "receipt.jpg"
    img_path.write_bytes(_dummy_img_bytes())
    ingested = ingest_file(img_path)

    deepseek = GeminiProvider({"id": "deepseek", "name": "DeepSeek", "api_key": "k", "supports_vision": False})
    with pytest.raises(AIProviderError, match="비전"):
        deepseek.complete("sys", "usr", images=ingested["images"])


def test_ai_analyze_does_not_write_db_and_apply_updates_gapji(ai_client):
    client, data_dir = ai_client
    site = client.post("/api/sites", json={"name": "AI 테스트 현장", "safety_budget": 10000000}).json()
    month = client.post(f"/api/sites/{site['id']}/months", json={"ym": "2026-10", "progress_rate": 0.2}).json()
    mid = month["id"]

    # 1. Analyze receipt image (DB must remain empty)
    img_bytes = _dummy_img_bytes()
    r_an = client.post(
        f"/api/months/{mid}/ai/analyze",
        data={"hint_kind": "receipt", "provider_id": "gemini"},
        files=[("files", ("rc1.jpg", img_bytes, "image/jpeg"))],
    )
    assert r_an.status_code == 200
    an_data = r_an.json()
    assert len(an_data["results"]) == 1
    cand_res = an_data["results"][0]
    assert cand_res["ok"] is True
    assert cand_res["result"]["lines"][0]["supply_amount"] == 120000
    assert cand_res["result"]["total_with_vat"] == 132000

    # Verify DB untouched after analyze
    m_before = client.get(f"/api/months/{mid}").json()
    assert len(m_before["items"]) == 0
    assert len(m_before["photos"]) == 0

    # 2. Apply candidate (1 item + 1 evidence photo)
    apply_payload = {
        "candidates": [
            {
                "kind": "receipt",
                "inbox_file": cand_res["inbox_file"],
                "lines": [
                    {
                        "category": 3,
                        "used_date": "2026-10-15",
                        "description": "안전화(지벤185)",
                        "qty": 1,
                        "unit_price": 120000,
                        "amount": 120000,
                    }
                ],
                "attach_evidence": True,
                "evidence_date": "2026-10-15",
                "evidence_amount": 132000,
                "evidence_content": "안전화(지벤185) 구입",
            }
        ]
    }
    r_ap = client.post(f"/api/months/{mid}/ai/apply", json=apply_payload)
    assert r_ap.status_code == 200
    ap_data = r_ap.json()
    assert len(ap_data["item_ids"]) == 1
    assert len(ap_data["photo_ids"]) == 1

    # Verify gapji updated with supply_amount (120,000), evidence photo has VAT amount (132,000) & stamp=0
    m_after = client.get(f"/api/months/{mid}").json()
    assert m_after["gapji"]["used"] == 120000
    assert m_after["photos"][0]["kind"] == "evidence"
    assert m_after["photos"][0]["amount"] == 132000
    assert m_after["photos"][0]["stamp"] == 0


def _dummy_img_with_exif_bytes(date_str: str = "2026:10:15 14:30:00") -> bytes:
    img = Image.new("RGB", (200, 150), color=(20, 120, 220))
    exif = img.getexif()
    exif[306] = date_str
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_ai_sc15_site_photo_exif_and_rejections(ai_client):
    client, data_dir = ai_client
    site = client.post("/api/sites", json={"name": "SC15 테스트 현장", "safety_budget": 10000000}).json()
    month = client.post(f"/api/sites/{site['id']}/months", json={"ym": "2026-10", "progress_rate": 0.2}).json()
    mid = month["id"]

    # 1. site_photo with EXIF JPEG -> taken_date == EXIF date ("2026.10.15")
    img_exif_bytes = _dummy_img_with_exif_bytes("2026:10:15 09:12:34")
    r1 = client.post(
        f"/api/months/{mid}/ai/analyze",
        data={"hint_kind": "site_photo", "provider_id": "gemini"},
        files=[("files", ("site_with_exif.jpg", img_exif_bytes, "image/jpeg"))],
    )
    assert r1.status_code == 200
    res1 = r1.json()["results"][0]
    assert res1["ok"] is True
    assert res1["result"]["taken_date"] == "2026.10.15"

    # 2. site_photo with image without EXIF -> taken_date == ""
    img_no_exif_bytes = _dummy_img_bytes()
    r2 = client.post(
        f"/api/months/{mid}/ai/analyze",
        data={"hint_kind": "site_photo", "provider_id": "gemini"},
        files=[("files", ("site_no_exif.jpg", img_no_exif_bytes, "image/jpeg"))],
    )
    assert r2.status_code == 200
    res2 = r2.json()["results"][0]
    assert res2["ok"] is True
    assert res2["result"]["taken_date"] == ""

    # 3. site_photo with PDF / CSV -> ok: False, error message
    csv_bytes = b"header1,header2\nval1,val2\n"
    r3 = client.post(
        f"/api/months/{mid}/ai/analyze",
        data={"hint_kind": "site_photo", "provider_id": "gemini"},
        files=[("files", ("document.csv", csv_bytes, "text/csv"))],
    )
    assert r3.status_code == 200
    res3 = r3.json()["results"][0]
    assert res3["ok"] is False
    assert "이미지 파일만 분석" in res3["error"]

    # 4. receipt and auto hint_kinds still support PDF/CSV (backward compatibility)
    r4 = client.post(
        f"/api/months/{mid}/ai/analyze",
        data={"hint_kind": "receipt", "provider_id": "gemini"},
        files=[("files", ("receipt.csv", csv_bytes, "text/csv"))],
    )
    assert r4.status_code == 200
    res4 = r4.json()["results"][0]
    assert res4["ok"] is True
    assert res4["result"]["kind"] == "receipt"
