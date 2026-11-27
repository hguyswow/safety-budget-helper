import json
from copy import deepcopy
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.db import get_data_dir

DEFAULT_PROVIDERS: List[Dict[str, Any]] = [
    {
        "id": "gemini",
        "name": "Google Gemini (기본)",
        "type": "gemini",
        "model": "gemini-2.5-flash",
        "base_url": "",
        "api_key": "",
        "supports_vision": True,
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "type": "openai",
        "model": "deepseek-chat",
        "base_url": "https://api.deepseek.com",
        "api_key": "",
        "supports_vision": False,
    },
    {
        "id": "lmstudio",
        "name": "LM Studio (로컬)",
        "type": "openai",
        "model": "local-model",
        "base_url": "http://localhost:1234/v1",
        "api_key": "",
        "supports_vision": True,
    },
    {
        "id": "ollama",
        "name": "Ollama (로컬)",
        "type": "openai",
        "model": "llama3.2-vision",
        "base_url": "http://localhost:11434/v1",
        "api_key": "",
        "supports_vision": True,
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "type": "openai",
        "model": "google/gemini-2.5-flash",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "supports_vision": True,
    },
    {
        "id": "opencode",
        "name": "OpenCode",
        "type": "openai",
        "model": "default",
        "base_url": "",
        "api_key": "",
        "supports_vision": True,
    },
    {
        "id": "custom",
        "name": "사용자 정의",
        "type": "openai",
        "model": "",
        "base_url": "",
        "api_key": "",
        "supports_vision": True,
    },
]


def get_settings_path() -> Path:
    return get_data_dir() / "ai_settings.json"


def mask_key(key: Optional[str]) -> str:
    if not key:
        return ""
    s = str(key).strip()
    if not s:
        return ""
    if len(s) <= 4:
        return "****"
    return "****" + s[-4:]


def is_masked_key(val: Optional[str]) -> bool:
    return bool(val and str(val).startswith("****"))


def load_settings() -> Dict[str, Any]:
    path = get_settings_path()
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("providers"), list):
                return data
        except Exception:
            pass
    return {
        "default_provider": "gemini",
        "providers": deepcopy(DEFAULT_PROVIDERS),
    }


def get_masked_settings() -> Dict[str, Any]:
    raw = load_settings()
    masked = deepcopy(raw)
    for p in masked.get("providers", []):
        raw_k = p.get("api_key", "")
        p["has_key"] = bool(raw_k)
        p["api_key"] = mask_key(raw_k)
    return masked


def save_settings(new_data: Dict[str, Any]) -> Dict[str, Any]:
    existing = load_settings()
    existing_keys = {p["id"]: p.get("api_key", "") for p in existing.get("providers", [])}

    providers_in = new_data.get("providers", [])
    cleaned_providers = []
    for p in providers_in:
        pid = str(p.get("id", "")).strip()
        if not pid:
            continue
        p_copy = {
            "id": pid,
            "name": str(p.get("name", pid)),
            "type": str(p.get("type", "openai")),
            "model": str(p.get("model", "")),
            "base_url": str(p.get("base_url", "")),
            "supports_vision": bool(p.get("supports_vision", True)),
        }
        in_key = str(p.get("api_key", "") or "").strip()
        if is_masked_key(in_key):
            p_copy["api_key"] = existing_keys.get(pid, "")
        else:
            p_copy["api_key"] = in_key
        cleaned_providers.append(p_copy)

    out = {
        "default_provider": str(new_data.get("default_provider") or existing.get("default_provider") or "gemini"),
        "providers": cleaned_providers,
    }
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return get_masked_settings()


def get_provider_config(provider_id: Optional[str] = None) -> Dict[str, Any]:
    settings = load_settings()
    target_id = provider_id or settings.get("default_provider") or "gemini"
    for p in settings.get("providers", []):
        if p.get("id") == target_id:
            return p
    if settings.get("providers"):
        return settings["providers"][0]
    return deepcopy(DEFAULT_PROVIDERS[0])
