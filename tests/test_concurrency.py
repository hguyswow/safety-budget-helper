import io
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from PIL import Image

from core.db import init_db


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_concurrent_photo_thumbnail_requests_no_programming_error(tmp_path):
    """20개 스레드로 썸네일 동시 요청 시 전부 200이고 SQLite ProgrammingError가 0건이어야 한다."""
    db_path = tmp_path / "concurrency.db"
    data_dir = tmp_path / "data"
    photos_dir = data_dir / "photos" / "1"
    photos_dir.mkdir(parents=True, exist_ok=True)

    conn = init_db(db_path)
    cur = conn.cursor()
    cur.execute("INSERT INTO sites (name, safety_budget) VALUES (?, ?)", ("동시성테스트", 10000000))
    sid = cur.lastrowid
    cur.execute("INSERT INTO months (site_id, ym, progress_rate) VALUES (?, ?, ?)", (sid, "2026-10", 0.2))
    mid = cur.lastrowid

    photo_ids = []
    for i in range(20):
        img_path = photos_dir / f"p_{i}.png"
        img = Image.new("RGB", (320, 240), (i * 10 % 255, 100, 150))
        img.save(img_path, format="PNG")
        rel_path = f"photos/1/p_{i}.png"
        cur.execute(
            "INSERT INTO photos (month_id, kind, file_path, stamp, sort_order) VALUES (?, ?, ?, ?, ?)",
            (mid, "evidence", rel_path, 0, i + 1),
        )
        photo_ids.append(cur.lastrowid)
    conn.commit()
    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert str(mode).lower() == "wal"

    port = _find_free_port()
    env = os.environ.copy()
    env["SAFETY_DB"] = str(db_path)
    env["SAFETY_DATA_DIR"] = str(data_dir)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        for _ in range(40):
            try:
                r = httpx.get(f"{base_url}/api/version", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.2)
        else:
            raise AssertionError("uvicorn server did not start in time")

        def fetch_thumb(pid: int):
            r = httpx.get(f"{base_url}/api/photos/{pid}/image?thumb=1", timeout=15.0)
            return r.status_code, len(r.content)

        with ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(fetch_thumb, photo_ids))

        assert len(results) == 20
        assert all(status == 200 and size > 0 for status, size in results), results
    finally:
        proc.terminate()
        try:
            _, stderr_out = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            _, stderr_out = proc.communicate(timeout=5)

    assert "ProgrammingError" not in stderr_out, stderr_out
