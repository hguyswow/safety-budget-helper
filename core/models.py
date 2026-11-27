from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

@dataclass
class Site:
    id: Optional[int] = None
    name: str = ""
    company: str = ""
    address: str = ""
    ceo: str = ""
    contract_amount: int = 0
    period: str = ""
    client: str = ""
    safety_budget: int = 0
    safety_manager: str = ""
    site_manager: str = ""
    created_at: Optional[str] = None

@dataclass
class MonthRecord:
    id: Optional[int] = None
    site_id: int = 0
    ym: str = ""
    progress_rate: float = 0.0
    written_date: Optional[str] = None
    updated_at: Optional[str] = None

@dataclass
class Item:
    id: Optional[int] = None
    month_id: int = 0
    category: int = 0
    used_date: Optional[str] = None
    description: str = ""
    qty: float = 0.0
    unit_price: int = 0
    amount: int = 0
    vat_amount: Optional[int] = None
    sort_order: int = 0

@dataclass
class Photo:
    id: Optional[int] = None
    month_id: int = 0
    kind: str = "site"  # 'site' or 'evidence'
    file_path: str = ""
    location: Optional[str] = None
    taken_date: Optional[str] = None
    content: Optional[str] = None
    amount: Optional[int] = None
    item_id: Optional[int] = None
    rotation: int = 0
    stamp: int = 1
    sort_order: int = 0
