import os
import sqlite3
from pathlib import Path
from typing import Optional, Union

from core.paths import get_data_dir, get_default_db_path

def get_connection(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    target = db_path if db_path is not None else get_default_db_path()
    if str(target) != ":memory:":
        target_path = Path(target)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target_path), timeout=10.0, check_same_thread=False)
    else:
        conn = sqlite3.connect(":memory:", timeout=10.0, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    company TEXT DEFAULT '',
    address TEXT DEFAULT '',
    ceo TEXT DEFAULT '',
    contract_amount INTEGER DEFAULT 0,
    period TEXT DEFAULT '',
    client TEXT DEFAULT '',
    safety_budget INTEGER DEFAULT 0,
    safety_manager TEXT DEFAULT '',
    site_manager TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS site_opening (
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    category INTEGER NOT NULL,
    amount INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (site_id, category)
);

CREATE TABLE IF NOT EXISTS months (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    ym TEXT NOT NULL,
    progress_rate REAL NOT NULL DEFAULT 0.0,
    written_date TEXT DEFAULT '',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (site_id, ym)
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month_id INTEGER NOT NULL REFERENCES months(id) ON DELETE CASCADE,
    category INTEGER NOT NULL,
    used_date TEXT DEFAULT '',
    description TEXT DEFAULT '',
    qty REAL NOT NULL DEFAULT 0.0,
    unit_price INTEGER NOT NULL DEFAULT 0,
    amount INTEGER NOT NULL DEFAULT 0,
    vat_amount INTEGER,
    sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month_id INTEGER NOT NULL REFERENCES months(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    file_path TEXT NOT NULL,
    location TEXT DEFAULT '',
    taken_date TEXT DEFAULT '',
    content TEXT DEFAULT '',
    amount INTEGER,
    item_id INTEGER REFERENCES items(id) ON DELETE SET NULL,
    rotation INTEGER DEFAULT 0,
    stamp INTEGER DEFAULT 1,
    sort_order INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_months_site_id ON months(site_id);
CREATE INDEX IF NOT EXISTS idx_items_month_id ON items(month_id);
CREATE INDEX IF NOT EXISTS idx_photos_month_id ON photos(month_id);
"""

def init_db(conn_or_path: Optional[Union[sqlite3.Connection, str, Path]] = None) -> sqlite3.Connection:
    if isinstance(conn_or_path, sqlite3.Connection):
        conn = conn_or_path
    else:
        conn = get_connection(conn_or_path)
    with conn:
        conn.executescript(SCHEMA_SQL)
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(photos)").fetchall()]
        if "rotation" not in cols:
            conn.execute("ALTER TABLE photos ADD COLUMN rotation INTEGER DEFAULT 0")
        if "stamp" not in cols:
            conn.execute("ALTER TABLE photos ADD COLUMN stamp INTEGER DEFAULT 1")
    mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
    if mode_row and str(mode_row[0]).lower() not in ("wal", "memory"):
        conn.execute("PRAGMA journal_mode=WAL;")
    return conn
