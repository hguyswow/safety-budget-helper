# photoboard — Vendored from picboard

- 원본 경로: `E:\dev\picboard\core` (커밋 `682cef7`)
- 복사 파일: `models.py`, `image_processor.py`, `pdf_exporter.py`, `excel_exporter.py`

## 수정 내역 (최소 수정)
1. `image_processor.py` (L5): `from core.models` → `from .models` (상대 임포트)
2. `pdf_exporter.py` (L10-11): `from core.models` → `from .models`, `from core.image_processor` → `from .image_processor` (상대 임포트)
3. `excel_exporter.py`:
   - (L14-15): `from core.models` → `from .models`, `from core.image_processor` → `from .image_processor` (상대 임포트)
   - `export_to_workbook(self, wb, sheet_title, items, project_name=None, table_config=None, temp_dir=None)` 진입점 추가 및 `_render_sheet` 분리 (기존 `export` 는 동일 동작 유지)
