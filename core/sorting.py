import re
from typing import Any, Dict, List, Optional, Tuple

_RE_YMD = re.compile(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$")
_RE_COMPACT_YMD = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_RE_MD = re.compile(r"^(\d{1,2})[-./](\d{1,2})$")
_RE_HANGUL_YMD = re.compile(r"^(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?$")
_RE_HANGUL_MD = re.compile(r"^(\d{1,2})\s*월\s*(\d{1,2})\s*일?$")

def parse_date_key(val: Any, default_year: Optional[int] = None) -> Tuple[int, int, int]:
    """
    여러 형식의 날짜 문자열을 (year, month, day) 정수 튜플로 변환합니다.
    빈 값, None, 파싱 불가 시 (9999, 99, 99)를 반환하여 맨 뒤로 정렬합니다.
    연도가 없는 형식(MM/DD 등)은 default_year(기본 2026)를 적용합니다.
    """
    if not val:
        return (9999, 99, 99)

    s = str(val).strip()
    if not s:
        return (9999, 99, 99)

    def_yr = default_year or 2026

    # 1. YYYY-MM-DD, YYYY.MM.DD, YYYY/MM/DD
    m = _RE_YMD.match(s)
    if m:
        try:
            return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # 2. YYYYMMDD
    m = _RE_COMPACT_YMD.match(s)
    if m:
        try:
            return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # 3. YYYY년 M월 D일
    m = _RE_HANGUL_YMD.match(s)
    if m:
        try:
            return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # 4. MM-DD, MM.DD, MM/DD
    m = _RE_MD.match(s)
    if m:
        try:
            return (def_yr, int(m.group(1)), int(m.group(2)))
        except ValueError:
            pass

    # 5. M월 D일
    m = _RE_HANGUL_MD.match(s)
    if m:
        try:
            return (def_yr, int(m.group(1)), int(m.group(2)))
        except ValueError:
            pass

    return (9999, 99, 99)

def sort_items(items: List[Dict[str, Any]], default_year: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    을지 항목을 정렬합니다.
    카테고리(category) 묶음 안에서 날짜순(월초->월말)으로 정렬하며,
    날짜가 없으면 맨 뒤, 같은 날짜는 sort_order, id 순으로 안정 정렬합니다.
    """
    def key_fn(it: Dict[str, Any]):
        cat = int(it.get("category") or 0)
        d_key = parse_date_key(it.get("used_date"), default_year=default_year)
        sort_ord = int(it.get("sort_order") if it.get("sort_order") is not None else 9999)
        item_id = int(it.get("id") or 0)
        return (cat, d_key, sort_ord, item_id)

    return sorted(items, key=key_fn)

def sort_photos(photos: List[Dict[str, Any]], default_year: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    사진 목록을 정렬합니다.
    kind별(site, evidence) 묶음 안에서 날짜순(월초->월말)으로 정렬하며,
    날짜가 없으면 맨 뒤, 같은 날짜는 sort_order, id 순으로 안정 정렬합니다.
    """
    def key_fn(p: Dict[str, Any]):
        kind = str(p.get("kind") or "")
        d_key = parse_date_key(p.get("taken_date"), default_year=default_year)
        sort_ord = int(p.get("sort_order") if p.get("sort_order") is not None else 9999)
        p_id = int(p.get("id") or 0)
        return (kind, d_key, sort_ord, p_id)

    return sorted(photos, key=key_fn)
