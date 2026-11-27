import json
import re
import time
from typing import Dict, Any, List, Optional

from core.categories import GAPJI_CATEGORIES
from .log import log_ai_call
from .providers import BaseProvider, AIProviderError

SYSTEM_PROMPT = f"""당신은 건설현장 산업안전보건관리비 정산 전문가입니다.
입력된 자료(영수증/거래명세서/세금계산서/카드내역/현장사진)를 분석하여 반드시 유효한 JSON 객체만 출력하세요.

[9개 항목 분류 기준]
1. {GAPJI_CATEGORIES[1]}: 안전관리자·보건관리자 인건비, 각종 업무수당
2. {GAPJI_CATEGORIES[2]}: 안전시설비(안전망, 추락방지망, 안전난간, 안전로프, 개구부 덮개, 안전표지판 등)
3. {GAPJI_CATEGORIES[3]}: 개인보호구 및 안전장구(안전화, 안전모, 안전대, 안전장화, 보안경, 신호수 용품 등)
4. {GAPJI_CATEGORIES[4]}: 안전진단비 등
5. {GAPJI_CATEGORIES[5]}: 안전보건교육 및 행사비(안전교육 교재, 현수막, 행사비 등)
6. {GAPJI_CATEGORIES[6]}: 근로자 건강장해 예방비(근로자 쉼터, 휴게시설, 생수/음료, 건강진단 등)
7. {GAPJI_CATEGORIES[7]}: 건설재해예방 기술지도비
8. {GAPJI_CATEGORIES[8]}: 본사사용비
9. {GAPJI_CATEGORIES[9]}: 위험성 평가 등에 따른 소요비용

[중요 금액 규칙]
- 을지 행의 supply_amount 는 **공급가액(부가세 제외, 정수 원)** 입니다.
- 증빙의 total_with_vat 는 **부가세 포함 총액(정수 원)** 입니다.
- 영수증에 부가세 포함 금액만 적혀 있다면 1.1로 나눈 반올림 정수를 supply_amount 로, 총액을 total_with_vat 로 넣으세요.

[Few-shot 예시]
예시 1 (영수증):
{{"kind":"receipt","vendor":"지벤안전","date":"2026-10-02","total_with_vat":132000,"lines":[{{"description":"안전화(지벤185)","qty":1,"unit_price":120000,"supply_amount":120000,"category":3,"confidence":0.98}}],"notes":""}}

예시 2 (영수증):
{{"kind":"receipt","vendor":"대성안전","date":"2026-10-06","total_with_vat":123200,"lines":[{{"description":"안전망(러셀망) 청1.5","qty":4,"unit_price":28000,"supply_amount":112000,"category":2,"confidence":0.95}}],"notes":""}}

예시 3 (현장 사진):
{{"kind":"site_photo","content":"안전화(지벤185) 구입","location":"감리단사무실","category_hint":3}}

[출력 스키마]
- 영수증/명세서/표: {{"kind":"receipt","vendor":"string","date":"YYYY-MM-DD","total_with_vat":int,"lines":[{{"description":"string","qty":number,"unit_price":int,"supply_amount":int,"category":1~9,"confidence":0~1}}],"notes":"string"}}
- 현장 사진: {{"kind":"site_photo","content":"string","location":"string","category_hint":1~9}}
"""


def strip_code_fences(text: str) -> str:
    s = (text or "").strip()
    m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", s, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return s


def parse_and_validate_ai_json(raw_text: str) -> Dict[str, Any]:
    cleaned = strip_code_fences(raw_text)
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("응답 JSON이 객체(dict)가 아닙니다.")

    kind = data.get("kind")
    if kind not in ("receipt", "site_photo"):
        # Infer if lines present
        if isinstance(data.get("lines"), list):
            kind = "receipt"
            data["kind"] = "receipt"
        elif "content" in data:
            kind = "site_photo"
            data["kind"] = "site_photo"
        else:
            raise ValueError("응답 JSON에 유효한 kind('receipt' 또는 'site_photo')가 없습니다.")

    if kind == "receipt":
        if not isinstance(data.get("lines"), list):
            raise ValueError("receipt 응답에 lines 배열이 없습니다.")
        for ln in data["lines"]:
            cat = int(ln.get("category", 2))
            ln["category"] = cat if 1 <= cat <= 9 else 2
            ln["qty"] = float(ln.get("qty", 1) or 1)
            ln["unit_price"] = int(round(float(ln.get("unit_price", 0) or 0)))
            ln["supply_amount"] = int(round(float(ln.get("supply_amount", 0) or 0)))
            ln["confidence"] = float(ln.get("confidence", 0.8) or 0.8)
        data["total_with_vat"] = int(round(float(data.get("total_with_vat", 0) or 0)))
    else:
        data["content"] = str(data.get("content") or "").strip()
        data["location"] = str(data.get("location") or "").strip()
        cat_hint = data.get("category_hint")
        if cat_hint is not None:
            try:
                c = int(cat_hint)
                data["category_hint"] = c if 1 <= c <= 9 else 2
            except (ValueError, TypeError):
                data["category_hint"] = 2

    return data


def _apply_math_and_date_warnings(parsed: Dict[str, Any], month_ym: str, base_warnings: List[str]) -> List[str]:
    warnings = list(base_warnings)
    if parsed.get("kind") != "receipt":
        return warnings

    date_str = str(parsed.get("date") or "").strip()
    if date_str and month_ym and not date_str.startswith(month_ym):
        warnings.append(f"해당 월({month_ym}) 외 날짜입니다: {date_str}")

    lines = parsed.get("lines", [])
    sum_supply = 0
    for ln in lines:
        ln_warn = []
        qty = float(ln.get("qty", 1))
        up = int(ln.get("unit_price", 0))
        sup = int(ln.get("supply_amount", 0))
        sum_supply += sup
        if abs(round(qty * up) - sup) > 1:
            ln_warn.append("수량×단가 ≠ 공급가")
        ln["warnings"] = ln_warn

    tot_vat = int(parsed.get("total_with_vat", 0))
    if tot_vat > 0 and sum_supply > 0:
        expected_vat_total = sum_supply * 1.1
        diff_ratio = abs(expected_vat_total - tot_vat) / float(tot_vat)
        if diff_ratio > 0.01:
            warnings.append(f"공급가 합계×1.1({int(round(expected_vat_total)):,})과 부가세포함 총액({tot_vat:,})이 다릅니다")

    return warnings


def extract_candidates(
    provider: BaseProvider,
    ingested: Dict[str, Any],
    month_ym: str,
) -> Dict[str, Any]:
    user_text = ingested["user_text"]
    images = ingested.get("images") or []
    base_warnings = list(ingested.get("warnings") or [])

    last_err: Optional[Exception] = None
    parsed: Optional[Dict[str, Any]] = None

    for attempt in range(2):
        prompt_to_send = user_text
        if attempt == 1 and last_err is not None:
            prompt_to_send = f"{user_text}\n\n[이전 응답 JSON 파싱 오류: {last_err}. 반드시 스키마에 맞는 순수 JSON만 다시 출력하세요.]"

        t0 = time.monotonic()
        raw_resp = ""
        try:
            raw_resp = provider.complete(SYSTEM_PROMPT, prompt_to_send, images=images)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            parsed = parse_and_validate_ai_json(raw_resp)
            log_ai_call(
                provider=provider.provider_id,
                model=provider.model,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt_to_send,
                images=images,
                response_text=raw_resp,
                elapsed_ms=elapsed_ms,
                success=True,
            )
            break
        except AIProviderError as e:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            log_ai_call(
                provider=provider.provider_id,
                model=provider.model,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt_to_send,
                images=images,
                response_text=raw_resp,
                elapsed_ms=elapsed_ms,
                success=False,
                error=str(e),
            )
            raise
        except Exception as e:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            last_err = e
            log_ai_call(
                provider=provider.provider_id,
                model=provider.model,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt_to_send,
                images=images,
                response_text=raw_resp,
                elapsed_ms=elapsed_ms,
                success=False,
                error=str(e),
            )
            if attempt == 1:
                raise AIProviderError(f"AI 응답 JSON 파싱 실패: {e}")

    assert parsed is not None
    warnings = _apply_math_and_date_warnings(parsed, month_ym, base_warnings)
    return {
        "filename": ingested["filename"],
        "result": parsed,
        "warnings": warnings,
    }
