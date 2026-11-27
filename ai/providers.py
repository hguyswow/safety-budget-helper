import base64
import json
import os
import time
from typing import Dict, Any, List, Optional

import httpx

from .log import sanitize_secrets


class AIProviderError(Exception):
    pass


class BaseProvider:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.provider_id = config.get("id", "")
        self.model = config.get("model", "")
        self.api_key = config.get("api_key", "")
        self.base_url = config.get("base_url", "")
        self.supports_vision = bool(config.get("supports_vision", True))

    def complete(self, system: str, user_text: str, images: Optional[List[Dict[str, Any]]] = None) -> str:
        raise NotImplementedError

    def _check_vision(self, images: Optional[List[Dict[str, Any]]]):
        if images and not self.supports_vision:
            raise AIProviderError(f"공급자 '{self.config.get('name', self.provider_id)}'는 이미지(비전) 인식을 지원하지 않습니다.")


class GeminiProvider(BaseProvider):
    def complete(self, system: str, user_text: str, images: Optional[List[Dict[str, Any]]] = None) -> str:
        self._check_vision(images)
        if not self.api_key:
            raise AIProviderError("Gemini API 키가 설정되지 않았습니다.")

        model = self.model or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"

        parts: List[Dict[str, Any]] = [{"text": user_text}]
        for im in (images or []):
            b64 = base64.b64encode(im["data"]).decode("ascii")
            parts.append({
                "inline_data": {
                    "mime_type": im.get("mime_type", "image/jpeg"),
                    "data": b64,
                }
            })

        payload = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"},
        }

        last_err = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=90.0) as client:
                    resp = client.post(url, json=payload)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.0)
                    continue
                if resp.status_code >= 400:
                    raise AIProviderError(f"Gemini API 오류 (HTTP {resp.status_code}): {sanitize_secrets(resp.text[:300])}")
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise AIProviderError("Gemini 응답에 candidates가 없습니다.")
                c_parts = candidates[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in c_parts)
            except httpx.HTTPError as e:
                last_err = AIProviderError(f"Gemini 네트워크 오류: {sanitize_secrets(str(e))}")
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                raise last_err
        raise last_err or AIProviderError("Gemini 요청 실패")


class OpenAICompatProvider(BaseProvider):
    def complete(self, system: str, user_text: str, images: Optional[List[Dict[str, Any]]] = None) -> str:
        self._check_vision(images)
        base = (self.base_url or "").rstrip("/")
        if not base:
            raise AIProviderError(f"공급자 '{self.config.get('name', self.provider_id)}'의 Base URL이 설정되지 않았습니다.")

        is_local = ("localhost" in base) or ("127.0.0.1" in base)
        if not self.api_key and not is_local:
            raise AIProviderError(f"공급자 '{self.config.get('name', self.provider_id)}'의 API 키가 설정되지 않았습니다.")

        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        if images:
            user_content: Any = [{"type": "text", "text": user_text}]
            for im in images:
                b64 = base64.b64encode(im["data"]).decode("ascii")
                mime = im.get("mime_type", "image/jpeg")
                user_content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                })
        else:
            user_content = user_text

        payload = {
            "model": self.model or "default",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.1,
        }

        last_err = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=90.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.0)
                    continue
                if resp.status_code >= 400:
                    raise AIProviderError(f"API 오류 (HTTP {resp.status_code}): {sanitize_secrets(resp.text[:300])}")
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise AIProviderError("응답에 choices가 없습니다.")
                return choices[0].get("message", {}).get("content", "")
            except httpx.HTTPError as e:
                last_err = AIProviderError(f"네트워크 오류: {sanitize_secrets(str(e))}")
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                raise last_err
        raise last_err or AIProviderError("요청 실패")


class FakeProvider(BaseProvider):
    """테스트 및 CDP 검증(SAFETY_AI_FAKE=1)용 결정적 더미 공급자"""
    def __init__(self, config: Optional[Dict[str, Any]] = None, responses: Optional[List[str]] = None):
        super().__init__(config or {"id": "fake", "name": "FakeProvider", "model": "fake-1", "supports_vision": True})
        self._responses = list(responses) if responses is not None else []
        self.calls: List[Dict[str, Any]] = []

    def complete(self, system: str, user_text: str, images: Optional[List[Dict[str, Any]]] = None) -> str:
        self._check_vision(images)
        self.calls.append({"system": system, "user_text": user_text, "images_count": len(images or [])})
        if self._responses:
            return self._responses.pop(0)
        if "연결 테스트" in user_text or "OK" in user_text:
            return json.dumps({"status": "ok"})
        if "site_photo" in user_text or "현장 사진" in user_text:
            return json.dumps({
                "kind": "site_photo",
                "content": "안전난간 설치",
                "location": "지상 1층",
                "category_hint": 2,
            }, ensure_ascii=False)
        return json.dumps({
            "kind": "receipt",
            "vendor": "안전상사",
            "date": "2026-10-15",
            "total_with_vat": 132000,
            "lines": [
                {
                    "description": "안전화(지벤185)",
                    "qty": 1,
                    "unit_price": 120000,
                    "supply_amount": 120000,
                    "category": 3,
                    "confidence": 0.95,
                }
            ],
            "notes": "",
        }, ensure_ascii=False)


def build_provider(config: Dict[str, Any]) -> BaseProvider:
    if os.environ.get("SAFETY_AI_FAKE") == "1":
        return FakeProvider(config)
    ptype = (config.get("type") or "openai").lower()
    if ptype == "gemini":
        return GeminiProvider(config)
    return OpenAICompatProvider(config)
