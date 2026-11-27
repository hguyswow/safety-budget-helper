import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    if is_frozen():
        if hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    env_dir = os.environ.get("SAFETY_DATA_DIR")
    if env_dir:
        p = Path(env_dir)
    elif is_frozen():
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(local_app) / "SafetyCash"
    else:
        p = Path(__file__).resolve().parent.parent / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_default_db_path() -> Path:
    env_db = os.getenv("SAFETY_DB")
    if env_db:
        return Path(env_db)
    return get_data_dir() / "safety.db"


def get_exports_dir() -> Path:
    if is_frozen():
        p = get_data_dir() / "exports"
    else:
        p = get_app_dir() / "exports"
    p.mkdir(parents=True, exist_ok=True)
    return p
