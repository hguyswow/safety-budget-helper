import os
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Union, Optional

from pypdf import PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from core.categories import GAPJI_CATEGORIES, EULJI_CATEGORIES
from exporter.context import build_photoboard_items
from photoboard.pdf_exporter import PDFExporter

# --- Font Registration ---
FONT_REGULAR = "GulimChe"
FONT_BOLD = "GulimBold"

def init_fonts():
    reg_names = pdfmetrics.getRegisteredFontNames()
    if FONT_REGULAR not in reg_names:
        if os.path.exists("C:/Windows/Fonts/gulim.ttc"):
            try:
                pdfmetrics.registerFont(TTFont(FONT_REGULAR, "C:/Windows/Fonts/gulim.ttc", subfontIndex=1))
            except Exception:
                pdfmetrics.registerFont(TTFont(FONT_REGULAR, "C:/Windows/Fonts/gulim.ttc", subfontIndex=0))
        elif os.path.exists("C:/Windows/Fonts/malgun.ttf"):
            pdfmetrics.registerFont(TTFont(FONT_REGULAR, "C:/Windows/Fonts/malgun.ttf"))
        else:
            # Fallback to standard
            pass

    if FONT_BOLD not in reg_names:
        if os.path.exists("C:/Windows/Fonts/malgunbd.ttf"):
            pdfmetrics.registerFont(TTFont(FONT_BOLD, "C:/Windows/Fonts/malgunbd.ttf"))
        elif os.path.exists("C:/Windows/Fonts/gulim.ttc"):
            pdfmetrics.registerFont(TTFont(FONT_BOLD, "C:/Windows/Fonts/gulim.ttc", subfontIndex=0))
        elif os.path.exists("C:/Windows/Fonts/malgun.ttf"):
            pdfmetrics.registerFont(TTFont(FONT_BOLD, "C:/Windows/Fonts/malgun.ttf"))

init_fonts()

PAGE_W, PAGE_H = A4  # 595.27 x 841.89 pt
MARGIN_X = 36.5
TABLE_W = PAGE_W - 2 * MARGIN_X  # ~522.27 pt

def format_currency(val: Union[int, float, None], show_zero: bool = False, prefix: str = "") -> str:
    if val is None:
        return "-"
    try:
        ival = int(round(float(val)))
    except (ValueError, TypeError):
        return "-"
    if ival == 0 and not show_zero:
        return "-"
    return f"{prefix}{ival:,}"

def format_percent(val: Union[int, float, None]) -> str:
    if val is None:
        return "0.00%"
    try:
        fval = float(val) * 100.0
    except (ValueError, TypeError):
        return "0.00%"
    return f"{fval:.2f}%"

# --- Cover Renderers ---
def render_cover(c: canvas.Canvas, ctx: Dict[str, Any]):
    ym_str = ctx["ym_ko"]  # e.g. "2026년 10월"
    month_num = ctx["month_num"]
    proj_name = ctx["project_name_single_line"]

    # 간지 (N월 산업안전관리비 사용내역) 1쪽만 출력
    c.setFont(FONT_BOLD, 28)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 175, f"{month_num}월 산업안전관리비 사용내역")

    c.setFont(FONT_BOLD, 24)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 450, ym_str)

    c.setFont(FONT_BOLD, 22)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 675, proj_name)

    c.showPage()

# --- Gapji Renderer ---
def render_gapji(c: canvas.Canvas, ctx: Dict[str, Any]):
    site = ctx["site"]
    gapji = ctx["gapji"]
    ym_str = ctx["ym_ko"]

    # 원본 실측 좌표 (A4 595.2 x 841.7 pt)
    # 바깥 테두리: x: 54.5 ~ 540.0 (W=485.5), y_top: 53.2 ~ 787.7 (H=734.5)
    X_LEFT = 54.5
    X_RIGHT = 540.0
    TABLE_W = X_RIGHT - X_LEFT
    Y_TOP = 53.2
    Y_BOTTOM = 787.7

    # 1. 바깥 외곽 테두리 (1pt 검정)
    c.setLineWidth(1.0)
    c.setStrokeColor(colors.black)
    c.rect(X_LEFT, PAGE_H - Y_BOTTOM, TABLE_W, Y_BOTTOM - Y_TOP, stroke=1, fill=0)

    # 2. 제목 행 (회색 배경 + 중앙 정렬 굵은 16pt)
    # y_top: 54.0 ~ 99.1
    c.setFillColor(colors.Color(0.816, 0.808, 0.808))
    c.rect(X_LEFT, PAGE_H - 99.1, TABLE_W, 99.1 - 54.0, stroke=1, fill=1)
    c.setFillColor(colors.black)
    title = f"{ym_str} 산업안전보건관리비 사용내역서"
    c.setFont(FONT_BOLD, 16)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 80.5, title)

    # 3. 정보표 (y_top 99.1 ~ 307.4)
    # Widths: [65.0, 127.0, 79.5, 79.5, 134.5] -> 485.5 pt
    col_w = [65.0, 127.0, 79.5, 79.5, 134.5]

    contract_amt_str = f"₩{site.get('contract_amount', 0):,}"
    safety_budget_str = f"₩{site.get('safety_budget', 0):,}"
    progress_rate_str = f"{float(ctx['month'].get('progress_rate', 0.0)) * 100:.2f}%"

    base_amt_str = f"₩{int(round(gapji.get('base_amount', 0))):,}"
    used_amt_str = f"₩{gapji.get('used', 0):,}"
    unused_amt_str = f"₩{gapji.get('unused', 0):,}"

    p_name = site.get("name", "").strip()

    info_data = [
        ["건설업체명", site.get("company", ""), "공    사    명", p_name, ""],
        ["소  재  지", site.get("address", ""), "대    표    자", site.get("ceo", ""), ""],
        ["공 사 금 액", contract_amt_str, "공  사  기  간", site.get("period", ""), ""],
        ["발  주  자", site.get("client", ""), "누 계 공 정 율", progress_rate_str, ""],
        ["계  상  된\n안전관리비", safety_budget_str, "공 사 진 척 에\n따  른  사  용\n기  준  금  액", "사용기준금액:", base_amt_str],
        ["", "", "", "실 사용 금액:", used_amt_str],
        ["", "", "", "미 사용 금액:", unused_amt_str],
    ]

    info_style = TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT_REGULAR),
        ("FONTSIZE", (0, 0), (-1, -1), 9.6),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # Headers background
        ("BACKGROUND", (0, 0), (0, 4), colors.HexColor("#F2F2F2")),
        ("BACKGROUND", (2, 0), (2, 4), colors.HexColor("#F2F2F2")),
        ("BACKGROUND", (3, 4), (3, 6), colors.HexColor("#F2F2F2")),
        # Spans
        ("SPAN", (3, 0), (4, 0)),  # 공사명
        ("SPAN", (3, 1), (4, 1)),  # 대표자
        ("SPAN", (3, 2), (4, 2)),  # 공사기간
        ("SPAN", (3, 3), (4, 3)),  # 누계공정율
        ("SPAN", (0, 4), (0, 6)),  # 계상된 안전관리비 헤더
        ("SPAN", (1, 4), (1, 6)),  # 계상된 안전관리비 값
        ("SPAN", (2, 4), (2, 6)),  # 공사진척에 따른 기준금액 헤더
        # Left/Right alignments for values
        ("ALIGN", (1, 0), (1, 1), "LEFT"),
        ("ALIGN", (1, 2), (1, 2), "RIGHT"),
        ("ALIGN", (1, 3), (1, 3), "LEFT"),
        ("ALIGN", (1, 4), (1, 6), "RIGHT"),
        ("ALIGN", (3, 0), (4, 0), "CENTER"),
        ("ALIGN", (3, 4), (3, 6), "LEFT"),
        ("ALIGN", (4, 4), (4, 6), "RIGHT"),
    ])

    info_table = Table(info_data, colWidths=col_w, rowHeights=[44.0, 32.0, 31.0, 32.0, 23.0, 23.0, 23.3])
    info_table.setStyle(info_style)

    # 4. 항목표 (Categories 1~9, y_top 319.1 ~ 647.0)
    # Widths: [192.5, 79.5, 79.5, 85.5, 48.5] -> 485.5 pt
    item_col_w = [192.5, 79.5, 79.5, 85.5, 48.5]

    item_data = [
        ["항        목", "전월누계\n사용금액", "당    월\n사용금액", "누    계\n사용금액", "누계사용\n비율(%)"],
        ["예   산   총   액", "", "", "", ""],
    ]

    for cat in gapji["categories"]:
        cat_id = cat["category"]
        if cat_id == 3:
            name_text = " 3. 개인보호구 및\n    안전장구 구입비 등"
        else:
            name_text = f" {GAPJI_CATEGORIES.get(cat_id, cat['name'])}"

        item_data.append([
            name_text,
            format_currency(cat["prev"]),
            format_currency(cat["cur"]),
            format_currency(cat["cum"]),
            format_percent(cat["ratio"]),
        ])

    tot = gapji["total"]
    item_data.append([
        "합       계",
        format_currency(tot["prev"]),
        format_currency(tot["cur"]),
        format_currency(tot["cum"]),
        format_percent(tot["ratio"]),
    ])

    item_row_heights = [31.9, 25.4, 27.6, 25.5, 39.5, 25.4, 25.4, 25.4, 25.5, 25.5, 25.4, 25.4]

    item_style = TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT_REGULAR),
        ("FONTSIZE", (0, 0), (-1, -1), 9.6),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.816, 0.808, 0.808)),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#FAFAFA")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F2F2F2")),
        # Category names left aligned
        ("ALIGN", (0, 2), (0, -2), "LEFT"),
        ("ALIGN", (0, 1), (0, 1), "CENTER"),
        ("ALIGN", (0, -1), (0, -1), "CENTER"),
        ("FONTNAME", (0, 1), (-1, 1), FONT_BOLD),
        ("FONTNAME", (0, -1), (-1, -1), FONT_BOLD),
        # Amounts right aligned
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        # Text colors: 당월 red
        ("TEXTCOLOR", (2, 2), (2, -1), colors.HexColor("#D32F2F")),
        # 예산총액 span
        ("SPAN", (0, 1), (-1, 1)),
    ])

    item_table = Table(item_data, colWidths=item_col_w, rowHeights=item_row_heights)
    item_table.setStyle(item_style)

    # 정보표 배치 (y_top: 99.1 ~ 307.4)
    w_info, h_info = info_table.wrap(TABLE_W, PAGE_H)
    info_table.drawOn(c, X_LEFT, PAGE_H - 307.4)

    # 항목표 배치 (y_top: 319.1 ~ 647.0)
    w_item, h_item = item_table.wrap(TABLE_W, PAGE_H)
    item_table.drawOn(c, X_LEFT, PAGE_H - 647.0)

    # 5. 하단 안내 문구 및 서명
    c.setFont(FONT_REGULAR, 9.6)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 670.0, "건설업 산업안전보건관리비 계상 및 사용기준 제10조 제1항의 규정에 의하여")
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 682.5, "위와 같이 사용내역서를 작성하였습니다.")

    # 작성일자
    c.setFont(FONT_REGULAR, 10.0)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 711.0, ctx.get("written_date_ko", ""))

    # 서명
    safe_mgr = site.get("safety_manager", "").strip() or " "
    site_mgr = site.get("site_manager", "").strip() or " "
    sig_text_safe = f"안전관리자   {safe_mgr} (서 명 또는 인)"
    sig_text_site = f"현장소장     {site_mgr} (서 명 또는 인)"

    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 740.0, sig_text_safe)
    c.drawCentredString(PAGE_W / 2.0, PAGE_H - 764.0, sig_text_site)

    c.showPage()

# --- Eulji Renderer (Multi-page capable) ---
def render_eulji(c: canvas.Canvas, ctx: Dict[str, Any]):
    ym_str = ctx["ym_ko"]
    items_by_cat = ctx["items_by_category"]

    # Eulji Columns: [125, 55, 162, 35, 70, 75] -> 522 pt
    eulji_col_w = [125.0, 55.0, 162.0, 35.0, 70.0, 75.0]

    cat_style = ParagraphStyle(
        "EuljiCatStyle",
        fontName=FONT_REGULAR,
        fontSize=8.5,
        leading=10.5,
        alignment=0,
        textColor=colors.black,
    )

    header_row = ["항        목", "사용일자", "사  용  내  역", "수 량", "단 가", "금   액"]

    # Build all rows
    all_rows = []
    # Row formats: (type, data, row_height, is_header, is_subtotal, is_total)
    for cat_id in range(1, 10):
        cat_name = EULJI_CATEGORIES.get(cat_id, f"  {cat_id}. 항목")
        cat_items = items_by_cat.get(cat_id, [])

        p_cat = Paragraph(cat_name, cat_style)
        pw, ph = p_cat.wrap(115.0, 200.0)
        cat_row_h = max(16.0, ph + 4.0)

        if not cat_items:
            # Empty row: cols B~E blank, col F "-"
            all_rows.append({
                "type": "item",
                "cells": [p_cat, "", "", "", "", "-"],
                "height": cat_row_h,
            })
            all_rows.append({
                "type": "subtotal",
                "cells": ["", "₩0", "", "", "", ""],
                "height": 15.0,
            })
        else:
            subtotal = sum(int(it.get("amount", 0)) for it in cat_items)
            for idx, it in enumerate(cat_items):
                cell_a = p_cat if idx == 0 else ""
                r_h = cat_row_h if idx == 0 else 15.0
                all_rows.append({
                    "type": "item",
                    "cells": [
                        cell_a,
                        it.get("display_date", ""),
                        str(it.get("description", "")),
                        f"{float(it.get('qty', 1.0)):g}",
                        f"{int(it.get('unit_price', 0)):,}",
                        f"{int(it.get('amount', 0)):,}",
                    ],
                    "height": r_h,
                })
            all_rows.append({
                "type": "subtotal",
                "cells": ["", f"₩{subtotal:,}", "", "", "", ""],
                "height": 15.0,
            })

    total_amt = ctx["total_items_amount"]
    all_rows.append({
        "type": "total",
        "cells": ["총  합  계", f"₩{total_amt:,}", "", "", "", ""],
        "height": 18.0,
    })

    # Pagination calculation
    TOP_MARGIN = 45.0
    BOTTOM_MARGIN = 40.0
    AVAILABLE_H = PAGE_H - TOP_MARGIN - BOTTOM_MARGIN  # ~756 pt
    HEADER_H = 22.0
    TITLE_H = 30.0

    current_idx = 0
    page_num = 1

    while current_idx < len(all_rows):
        # Start new page
        c.setFont(FONT_BOLD, 15)
        c.drawCentredString(PAGE_W / 2.0, PAGE_H - 48, f"{ym_str} 항목별 사용내역")

        # Determine how many rows fit on this page
        current_y_limit = AVAILABLE_H - TITLE_H - HEADER_H
        page_rows = []
        page_h = 0.0

        while current_idx < len(all_rows):
            r = all_rows[current_idx]
            if page_h + r["height"] > current_y_limit and len(page_rows) > 0:
                # If next is subtotal or total, try not to orphan unless necessary
                break
            page_rows.append(r)
            page_h += r["height"]
            current_idx += 1

        # Build Table for this page
        table_data = [header_row]
        row_heights = [HEADER_H]
        style_cmds = [
            ("FONTNAME", (0, 0), (-1, -1), FONT_REGULAR),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F2F2")),
            ("LEFTPADDING", (0, 0), (0, -1), 3),
            ("RIGHTPADDING", (0, 0), (0, -1), 3),
        ]

        for r_idx, r in enumerate(page_rows):
            t_row_idx = r_idx + 1  # after header
            table_data.append(r["cells"])
            row_heights.append(r["height"])

            if r["type"] == "subtotal":
                style_cmds.append(("SPAN", (1, t_row_idx), (5, t_row_idx)))
                style_cmds.append(("ALIGN", (1, t_row_idx), (5, t_row_idx), "RIGHT"))
                style_cmds.append(("BACKGROUND", (1, t_row_idx), (5, t_row_idx), colors.HexColor("#FAFAFA")))
            elif r["type"] == "total":
                style_cmds.append(("SPAN", (1, t_row_idx), (5, t_row_idx)))
                style_cmds.append(("ALIGN", (0, t_row_idx), (0, t_row_idx), "CENTER"))
                style_cmds.append(("ALIGN", (1, t_row_idx), (5, t_row_idx), "RIGHT"))
                style_cmds.append(("BACKGROUND", (0, t_row_idx), (-1, t_row_idx), colors.HexColor("#EEEEEE")))
                style_cmds.append(("FONTNAME", (0, t_row_idx), (-1, t_row_idx), FONT_BOLD))
            else:
                # item row
                style_cmds.append(("ALIGN", (0, t_row_idx), (0, t_row_idx), "LEFT"))
                style_cmds.append(("ALIGN", (1, t_row_idx), (1, t_row_idx), "CENTER"))
                style_cmds.append(("ALIGN", (2, t_row_idx), (2, t_row_idx), "LEFT"))
                style_cmds.append(("ALIGN", (3, t_row_idx), (3, t_row_idx), "CENTER"))
                style_cmds.append(("ALIGN", (4, t_row_idx), (5, t_row_idx), "RIGHT"))

        t = Table(table_data, colWidths=eulji_col_w, rowHeights=row_heights)
        t.setStyle(TableStyle(style_cmds))

        w, h = t.wrap(TABLE_W, PAGE_H)
        t.drawOn(c, MARGIN_X, PAGE_H - 68 - h)
        c.showPage()
        page_num += 1

def export_pdf(ctx: Dict[str, Any], output_path: Union[str, Path], parts: Optional[List[str]] = None) -> str:
    if parts is None:
        parts = ["cover", "gapji", "eulji", "photos", "evidence"]

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="sc3_pdf_") as tmpdir:
        tmp_path = Path(tmpdir)
        part_pdfs: List[Path] = []
        proj_name = ctx.get("project_name_single_line", "")

        def _render_canvas_part(name: str, render_fn):
            p = tmp_path / f"{name}.pdf"
            c = canvas.Canvas(str(p), pagesize=A4)
            render_fn(c, ctx)
            c.save()
            part_pdfs.append(p)

        # Render in exact order: 간지 → 갑지 → 을지 → 공사사진첩 → 증빙
        if "cover" in parts:
            _render_canvas_part("01_cover", render_cover)
        if "gapji" in parts:
            _render_canvas_part("02_gapji", render_gapji)
        if "eulji" in parts:
            _render_canvas_part("03_eulji", render_eulji)
        if "photos" in parts and ctx.get("site_photos"):
            pb_items, pb_cfg = build_photoboard_items(ctx["site_photos"], "site")
            p = tmp_path / "04_photos.pdf"
            if PDFExporter().export(pb_items, str(p), project_name=proj_name, table_config=pb_cfg):
                part_pdfs.append(p)
        if "evidence" in parts and ctx.get("evidence_photos"):
            pb_items, pb_cfg = build_photoboard_items(ctx["evidence_photos"], "evidence")
            p = tmp_path / "05_evidence.pdf"
            if PDFExporter().export(pb_items, str(p), project_name=proj_name, table_config=pb_cfg):
                part_pdfs.append(p)

        writer = PdfWriter()
        for pdf_p in part_pdfs:
            writer.append(str(pdf_p))
        with open(out_file, "wb") as f_out:
            writer.write(f_out)

    return str(out_file)
