import csv
import io
from pathlib import Path
from typing import Dict, Any, List

import fitz
import openpyxl
from PIL import Image, ImageOps

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
PDF_EXTS = {".pdf"}
TABLE_EXTS = {".xlsx", ".xlsm", ".csv"}


def _encode_pil_image(img: Image.Image, max_side: int = 2000) -> bytes:
    img = ImageOps.exif_transpose(img)
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def ingest_file(file_path: Path, hint_kind: str = "auto") -> Dict[str, Any]:
    file_path = Path(file_path)
    ext = file_path.suffix.lower()
    warnings: List[str] = []

    if hint_kind == "site_photo" and ext not in IMAGE_EXTS:
        raise ValueError("현장 사진은 이미지 파일만 분석할 수 있습니다")

    if ext in IMAGE_EXTS:
        with Image.open(file_path) as img:
            img_bytes = _encode_pil_image(img, max_side=2000)
        kind = "site_photo" if hint_kind == "site_photo" else "receipt"
        prompt_hint = "현장 사진(site_photo)" if kind == "site_photo" else "영수증/거래명세서(receipt)"
        return {
            "filename": file_path.name,
            "kind": kind,
            "is_image_source": True,
            "user_text": f"첨부된 이미지({file_path.name})를 {prompt_hint} 기준으로 분석하여 JSON으로 반환하세요.",
            "images": [{"filename": file_path.name, "data": img_bytes, "mime_type": "image/jpeg"}],
            "warnings": warnings,
        }

    if ext in PDF_EXTS:
        doc = fitz.open(str(file_path))
        try:
            total_pages = len(doc)
            texts = []
            for idx in range(min(total_pages, 5)):
                texts.append(doc[idx].get_text().strip())
            combined_text = "\n".join(t for t in texts if t)

            if total_pages > 5:
                warnings.append(f"PDF는 최대 5쪽까지만 분석됩니다. (전체 {total_pages}쪽)")

            if len(combined_text) >= 50:
                return {
                    "filename": file_path.name,
                    "kind": "receipt",
                    "is_image_source": False,
                    "user_text": f"PDF 명세서/세금계산서({file_path.name}) 텍스트 내용입니다:\n\n{combined_text[:15000]}",
                    "images": [],
                    "warnings": warnings,
                }

            # Scanned PDF -> render up to 5 pages to images
            images = []
            for idx in range(min(total_pages, 5)):
                pix = doc[idx].get_pixmap(dpi=150)
                with Image.frombytes("RGB", [pix.width, pix.height], pix.samples) as pil_img:
                    img_bytes = _encode_pil_image(pil_img, max_side=2000)
                images.append({
                    "filename": f"{file_path.name}_p{idx + 1}.jpg",
                    "data": img_bytes,
                    "mime_type": "image/jpeg",
                })
            return {
                "filename": file_path.name,
                "kind": "receipt",
                "is_image_source": True,
                "user_text": f"스캔된 PDF 명세서/세금계산서({file_path.name}, {len(images)}쪽) 이미지를 분석하여 JSON으로 반환하세요.",
                "images": images,
                "warnings": warnings,
            }
        finally:
            doc.close()

    if ext in TABLE_EXTS:
        rows_text: List[str] = []
        total_rows = 0
        if ext == ".csv":
            raw = file_path.read_bytes()
            text = None
            for enc in ("utf-8-sig", "cp949", "euc-kr"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            if text is None:
                text = raw.decode("utf-8", errors="replace")
            reader = csv.reader(io.StringIO(text))
            for r in reader:
                if not any(str(c).strip() for c in r):
                    continue
                total_rows += 1
                if total_rows <= 300:
                    rows_text.append("\t".join(str(c).strip() for c in r))
        else:
            wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
            try:
                ws = wb.active
                for r in ws.iter_rows(values_only=True):
                    if not any(c is not None and str(c).strip() != "" for c in r):
                        continue
                    total_rows += 1
                    if total_rows <= 300:
                        rows_text.append("\t".join("" if c is None else str(c).strip() for c in r))
            finally:
                wb.close()

        if total_rows > 300:
            warnings.append(f"표 자료는 최대 300행까지만 분석됩니다. (전체 {total_rows}행)")

        table_body = "\n".join(rows_text)
        return {
            "filename": file_path.name,
            "kind": "receipt",
            "is_image_source": False,
            "user_text": f"카드/통장/거래내역 표({file_path.name}) 데이터입니다. 날짜 열과 금액 열을 판별해 안전관리비 해당 항목을 JSON으로 추출하세요:\n\n{table_body}",
            "images": [],
            "warnings": warnings,
        }

    raise ValueError(f"지원하지 않는 파일 형식입니다: {ext}")
