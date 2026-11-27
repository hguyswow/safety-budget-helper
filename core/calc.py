from typing import Optional, List, Dict, Any, Union
from core.models import Site, Item
from core.categories import CATEGORIES

def _get_item_attr(item: Union[Item, Dict[str, Any]], attr: str, default: Any = 0) -> Any:
    if isinstance(item, dict):
        return item.get(attr, default)
    return getattr(item, attr, default)

def compute_gapji(
    site: Optional[Site],
    opening: Dict[int, int],
    months_before: List[List[Union[Item, Dict[str, Any]]]],
    current_items: List[Union[Item, Dict[str, Any]]],
    progress_rate: float,
) -> Dict[str, Any]:
    safety_budget = site.safety_budget if site else 0
    categories_list = []

    total_prev = 0
    total_cur = 0
    total_cum = 0

    for cat_id in range(1, 10):
        prev = int(opening.get(cat_id, 0))
        for m_items in months_before:
            for it in m_items:
                c = _get_item_attr(it, "category", 0)
                if c == cat_id:
                    prev += int(_get_item_attr(it, "amount", 0))

        cur = 0
        for it in current_items:
            c = _get_item_attr(it, "category", 0)
            if c == cat_id:
                cur += int(_get_item_attr(it, "amount", 0))

        cum = prev + cur
        ratio = (cum / safety_budget) if safety_budget > 0 else 0.0

        total_prev += prev
        total_cur += cur
        total_cum += cum

        categories_list.append({
            "category": cat_id,
            "name": CATEGORIES.get(cat_id, f"항목 {cat_id}"),
            "prev": prev,
            "cur": cur,
            "cum": cum,
            "ratio": ratio,
        })

    total_ratio = (total_cum / safety_budget) if safety_budget > 0 else 0.0
    base_amount = float(safety_budget) * float(progress_rate)
    used = total_cum
    unused = safety_budget - used

    return {
        "site_id": site.id if site else None,
        "safety_budget": safety_budget,
        "progress_rate": progress_rate,
        "base_amount": base_amount,
        "used": used,
        "unused": unused,
        "categories": categories_list,
        "total": {
            "prev": total_prev,
            "cur": total_cur,
            "cum": total_cum,
            "ratio": total_ratio,
        },
    }
