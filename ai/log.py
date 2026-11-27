import datetime
import hashlib
import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.db import get_data_dir


def sanitize_secrets(text: str) -> str:
    if not text:
        return ""
    # Strip ?key=... or &key=... and Bearer tokens
    cleaned = re.sub(r"([?&]key=)[^&\s\"']+", r"\1***", str(text))
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def log_ai_call(
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    images: Optional[List[Dict[str, Any]]],
    response_text: str,
    elapsed_ms: int,
    success: bool,
    error: Optional[str] = None,
) -> Path:
    now = datetime.datetime.now()
    log_dir = get_data_dir() / "ai_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{now.strftime('%Y-%m-%d')}.jsonl"

    img_meta = []
    for im in (images or []):
        raw_bytes = im.get("data", b"")
        sha = hashlib.sha256(raw_bytes).hexdigest() if raw_bytes else ""
        img_meta.append({
            "filename": im.get("filename", "image"),
            "sha256": sha,
            "bytes": len(raw_bytes),
        })

    entry = {
        "timestamp": now.isoformat(timespec="seconds"),
        "provider": provider,
        "model": model,
        "system_prompt": sanitize_secrets(system_prompt),
        "user_prompt": sanitize_secrets(user_prompt),
        "images": img_meta,
        "response": sanitize_secrets(response_text),
        "elapsed_ms": elapsed_ms,
        "success": success,
        "error": sanitize_secrets(error) if error else None,
    }

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return log_file
