import os
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Union, Optional

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from core.categories import GAPJI_CATEGORIES, EULJI_CATEGORIES
from exporter.context import build_photoboard_items
from photoboard.excel_exporter import ExcelExporter

FONT_NAME = "굴림체"

THIN_BORDER = Border(
    left=Side(style="thin", color="000000"),
    right=Side(style="thin", color="000000"),
    top=Side(style="thin", color="000000"),
    bottom=Side(style="thin", color="000000"),
)

HEADER_FILL = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
SUBTOTAL_FILL = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
TOTAL_FILL = PatternFill(start_color="EEEEEE", end_color="EEEEEE", fill_type="solid")

def style_range(ws, cell_range: str, border=None, fill=None, font=None, alignment=None):
    for row in ws[cell_range]:
        for cell in row:
            if border:
                cell.border = border
            if fill:
                cell.fill = fill
            if font:
                cell.font = font
            if alignment:
                cell.alignment = alignment

def render_cover_sheet(wb: openpyxl.Workbook, ctx: Dict[str, Any]):
    ws = wb.create_sheet(title="표지")
    ws.views.sheetView[0].showGridLines = True
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.print_area = "A1:H45"

    ws.page_margins.left = 0.5
    ws.page_margins.right = 0.5
    ws.page_margins.top = 0.75
    ws.page_margins.bottom = 0.75

    for col in range(1, 9):
        ws.column_dimensions[get_column_letter(col)].width = 9.0

    ym_str = ctx["ym_ko"]
    month_num = ctx["month_num"]
    proj_name = ctx["project_name_single_line"]

    # 간지 (N월 산업안전관리비 사용내역) 1쪽
    ws.merge_cells("A7:H7")
    c = ws["A7"]
    c.value = f"{month_num}월 산업안전관리비 사용내역"
    c.font = Font(name=FONT_NAME, size=28, bold=True)
    c.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)
    ws.row_dimensions[7].height = 45.0

    ws.merge_cells("A26:H26")
    c = ws["A26"]
    c.value = ym_str
    c.font = Font(name=FONT_NAME, size=24, bold=True)
    c.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)
    ws.row_dimensions[26].height = 40.0

    ws.merge_cells("A41:H41")
    c = ws["A41"]
    c.value = proj_name
    c.font = Font(name=FONT_NAME, size=20 if len(proj_name) > 25 else 22, bold=True)
    c.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)
    ws.row_dimensions[41].height = 38.0

def render_gapji_sheet(wb: openpyxl.Workbook, ctx: Dict[str, Any]):
    ws = wb.create_sheet(title="갑지")
    ws.views.sheetView[0].showGridLines = True
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    # Column widths: A 9.9, B 19.3, C 12.1, D 11.5, E 12.9, F 7.5
    ws.column_dimensions["A"].width = 10.0
    ws.column_dimensions["B"].width = 19.5
    ws.column_dimensions["C"].width = 12.5
    ws.column_dimensions["D"].width = 12.0
    ws.column_dimensions["E"].width = 13.0
    ws.column_dimensions["F"].width = 8.0

    site = ctx["site"]
    gapji = ctx["gapji"]
    ym_str = ctx["ym_ko"]

    # 1. Title
    ws.merge_cells("A1:F1")
    t_cell = ws["A1"]
    t_cell.value = f"{ym_str} 산업안전보건관리비 사용내역서"
    t_cell.font = Font(name=FONT_NAME, size=16, bold=True)
    t_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 35.0

    # 2. Info Table
    info_rows = [
        (2, "건설업체명", site.get("company", ""), "공    사    명", site.get("name", "")),
        (3, "소  재  지", site.get("address", ""), "대    표    자", site.get("ceo", "")),
        (4, "공 사 금 액", site.get("contract_amount", 0), "공  사  기  간", site.get("period", "")),
        (5, "발  주  자", site.get("client", ""), "누 계 공 정 율", float(ctx["month"].get("progress_rate", 0.0))),
    ]

    for r_idx, lbl1, val1, lbl2, val2 in info_rows:
        ws.row_dimensions[r_idx].height = 22.0
        ws.cell(r_idx, 1, lbl1)
        ws.cell(r_idx, 2, val1)
        ws.cell(r_idx, 3, lbl2)
        ws.merge_cells(start_row=r_idx, start_column=4, end_row=r_idx, end_column=6)
        ws.cell(r_idx, 4, val2)

    # Number formats for info table
    ws["B4"].number_format = '"₩"#,##0'
    ws["D5"].number_format = "0.00%"

    # Rows 6~8
    ws.row_dimensions[6].height = 19.0
    ws.row_dimensions[7].height = 19.0
    ws.row_dimensions[8].height = 19.0

    ws.merge_cells("A6:A8")
    ws["A6"] = "계  상  된 \n안전관리비"
    ws.merge_cells("B6:B8")
    ws["B6"] = site.get("safety_budget", 0)
    ws["B6"].number_format = '"₩"#,##0'

    ws.merge_cells("C6:C8")
    ws["C6"] = "공 사 진 척 에 따  른  사  용 기  준  금  액"

    ws["D6"] = "사용기준금액:"
    ws.merge_cells("E6:F6")
    ws["E6"] = int(round(gapji.get("base_amount", 0)))
    ws["E6"].number_format = '"₩"#,##0'

    ws["D7"] = "실 사용 금액:"
    ws.merge_cells("E7:F7")
    ws["E7"] = gapji.get("used", 0)
    ws["E7"].number_format = '"₩"#,##0'

    ws["D8"] = "미 사용 금액:"
    ws.merge_cells("E8:F8")
    ws["E8"] = gapji.get("unused", 0)
    ws["E8"].number_format = '"₩"#,##0'

    # Apply borders and styles to info table
    for r in range(2, 9):
        for c in range(1, 7):
            cell = ws.cell(r, c)
            cell.border = THIN_BORDER
            cell.font = Font(name=FONT_NAME, size=9)
            if c in (1, 3) or (r >= 6 and c == 4):
                cell.fill = HEADER_FILL
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            elif c == 2:
                if r == 4 or r >= 6:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            elif c >= 4:
                if r >= 6 and c == 5:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # 3. Item Table
    ws.row_dimensions[10].height = 26.0
    ws.cell(10, 1, "항        목")
    ws.cell(10, 3, "전월누계\n사용금액")
    ws.cell(10, 4, "당    월 \n사용금액")
    ws.cell(10, 5, "누    계 \n사용금액")
    ws.cell(10, 6, "누계사용\n비율(%)")
    ws.merge_cells("A10:B10")

    ws.row_dimensions[11].height = 17.0
    ws.cell(11, 1, "예   산   총   액")
    ws.merge_cells("A11:B11")

    # Categories 1~9 (Rows 12~20)
    for idx, cat in enumerate(gapji["categories"]):
        r_idx = 12 + idx
        ws.row_dimensions[r_idx].height = 16.0
        ws.cell(r_idx, 1, f" {GAPJI_CATEGORIES.get(cat['category'], cat['name'])}")
        ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=2)

        c_prev = ws.cell(r_idx, 3, cat["prev"])
        c_prev.number_format = '_(* #,##0_);_(* (#,##0);_(* "-"_);_(@_)'

        c_cur = ws.cell(r_idx, 4, cat["cur"])
        c_cur.number_format = '_(* #,##0_);_(* (#,##0);_(* "-"_);_(@_)'
        c_cur.font = Font(name=FONT_NAME, size=8.5, color="D32F2F")

        c_cum = ws.cell(r_idx, 5, cat["cum"])
        c_cum.number_format = '_(* #,##0_);_(* (#,##0);_(* "-"_);_(@_)'

        c_ratio = ws.cell(r_idx, 6, cat["ratio"])
        c_ratio.number_format = "0.00%"

    # Summary Row 21
    ws.row_dimensions[21].height = 18.0
    ws.cell(21, 1, "합       계")
    ws.merge_cells("A21:B21")

    tot = gapji["total"]
    c_tp = ws.cell(21, 3, tot["prev"])
    c_tp.number_format = '#,##0'

    c_tc = ws.cell(21, 4, tot["cur"])
    c_tc.number_format = '#,##0'
    c_tc.font = Font(name=FONT_NAME, size=9, bold=True, color="D32F2F")

    c_tu = ws.cell(21, 5, tot["cum"])
    c_tu.number_format = '#,##0'

    c_tr = ws.cell(21, 6, tot["ratio"])
    c_tr.number_format = "0.00%"

    # Apply styles to Item Table
    for r in range(10, 22):
        for c in range(1, 7):
            cell = ws.cell(r, c)
            cell.border = THIN_BORDER
            if r == 10:
                cell.fill = HEADER_FILL
                cell.font = Font(name=FONT_NAME, size=8.5, bold=True)
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            elif r == 11:
                cell.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
                cell.font = Font(name=FONT_NAME, size=8.5)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif r == 21:
                cell.fill = HEADER_FILL
                if c not in (4,):
                    cell.font = Font(name=FONT_NAME, size=9, bold=True)
                if c in (1, 2):
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                if c not in (4,):
                    cell.font = Font(name=FONT_NAME, size=8.5)
                if c in (1, 2):
                    cell.alignment = Alignment(horizontal="left", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="right", vertical="center")

    # 4. Confirmation Text
    ws.row_dimensions[23].height = 28.0
    ws.merge_cells("A23:F23")
    c_conf = ws["A23"]
    c_conf.value = " 건설업 산업안전보건관리비 계상 및 사용기준 제10조 제1항의 규정에 의하여\n 위와 같이 사용내역서를 작성하였습니다."
    c_conf.font = Font(name=FONT_NAME, size=9)
    c_conf.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[24].height = 24.0
    ws.merge_cells("A24:F24")
    c_date = ws["A24"]
    c_date.value = ctx.get("written_date_ko", "") or f"{ctx['year']} 년   {ctx['month_num']}월   31일"
    c_date.font = Font(name=FONT_NAME, size=9.5)
    c_date.alignment = Alignment(horizontal="center", vertical="center")

    ws.row_dimensions[25].height = 40.0
    ws.merge_cells("A25:F26")
    safe_mgr = site.get("safety_manager", "").strip() or " "
    site_mgr = site.get("site_manager", "").strip() or " "
    c_sig = ws["A25"]
    c_sig.value = f"           안전관리자   {safe_mgr} (서 명 또는 인)          \n\n           현장소장     {site_mgr} (서 명 또는 인)"
    c_sig.font = Font(name=FONT_NAME, size=9.5)
    c_sig.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

def render_eulji_sheet(wb: openpyxl.Workbook, ctx: Dict[str, Any]):
    ws = wb.create_sheet(title="을지")
    ws.views.sheetView[0].showGridLines = True
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "2:2"

    # Column widths: A 23.4, B 10.7, C 21.4, D 6.4, E 10.0, F 11.1
    ws.column_dimensions["A"].width = 24.0
    ws.column_dimensions["B"].width = 11.0
    ws.column_dimensions["C"].width = 22.0
    ws.column_dimensions["D"].width = 7.0
    ws.column_dimensions["E"].width = 11.0
    ws.column_dimensions["F"].width = 12.0

    ym_str = ctx["ym_ko"]
    items_by_cat = ctx["items_by_category"]

    # Title
    ws.row_dimensions[1].height = 30.0
    ws.merge_cells("A1:F1")
    t = ws["A1"]
    t.value = f"{ym_str} 항목별 사용내역"
    t.font = Font(name=FONT_NAME, size=16, bold=True)
    t.alignment = Alignment(horizontal="center", vertical="center")

    # Header Row 2
    ws.row_dimensions[2].height = 22.0
    headers = ["항        목", "사용일자", "사  용  내  역", "수 량", "단 가", "금   액"]
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(2, c_idx, h)
        cell.font = Font(name=FONT_NAME, size=9, bold=True)
        cell.fill = HEADER_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")

    curr_row = 3
    for cat_id in range(1, 10):
        cat_name = EULJI_CATEGORIES.get(cat_id, f"{cat_id}. 항목")
        cat_items = items_by_cat.get(cat_id, [])
        cat_row_h = 28.0 if len(cat_name) > 16 else 18.0

        if not cat_items:
            # Empty row: cols B~E blank, col F "-"
            ws.row_dimensions[curr_row].height = cat_row_h
            ws.cell(curr_row, 1, cat_name)
            for c in range(2, 6):
                ws.cell(curr_row, c, "")
            ws.cell(curr_row, 6, "-")
            for c in range(1, 7):
                cell = ws.cell(curr_row, c)
                cell.border = THIN_BORDER
                cell.font = Font(name=FONT_NAME, size=8.5)
                if c == 1:
                    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                else:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
            curr_row += 1

            # Subtotal row
            ws.row_dimensions[curr_row].height = 16.0
            ws.cell(curr_row, 1, "")
            ws.merge_cells(start_row=curr_row, start_column=2, end_row=curr_row, end_column=6)
            sub_c = ws.cell(curr_row, 2, "₩0")
            for c in range(1, 7):
                cell = ws.cell(curr_row, c)
                cell.border = THIN_BORDER
                cell.fill = SUBTOTAL_FILL
            sub_c.font = Font(name=FONT_NAME, size=8.5)
            sub_c.alignment = Alignment(horizontal="right", vertical="center")
            curr_row += 1
        else:
            subtotal = sum(int(it.get("amount", 0)) for it in cat_items)
            for idx, it in enumerate(cat_items):
                r_h = cat_row_h if idx == 0 else 16.0
                ws.row_dimensions[curr_row].height = r_h
                if idx == 0:
                    ws.cell(curr_row, 1, cat_name)
                else:
                    ws.cell(curr_row, 1, "")

                qty_val = float(it.get("qty", 1.0))
                ws.cell(curr_row, 2, it.get("display_date", ""))
                ws.cell(curr_row, 3, str(it.get("description", "")))
                ws.cell(curr_row, 4, qty_val)
                ws.cell(curr_row, 5, int(it.get("unit_price", 0)))
                ws.cell(curr_row, 6, int(it.get("amount", 0)))

                if qty_val == int(qty_val):
                    ws.cell(curr_row, 4).number_format = "#,##0"
                else:
                    ws.cell(curr_row, 4).number_format = "#,##0.##"
                ws.cell(curr_row, 5).number_format = "#,##0"
                ws.cell(curr_row, 6).number_format = "#,##0"

                for c in range(1, 7):
                    cell = ws.cell(curr_row, c)
                    cell.border = THIN_BORDER
                    cell.font = Font(name=FONT_NAME, size=8.5)
                    if c == 1:
                        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                    elif c in (2, 4):
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    elif c == 3:
                        cell.alignment = Alignment(horizontal="left", vertical="center")
                    else:
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                curr_row += 1

            # Subtotal row
            ws.row_dimensions[curr_row].height = 16.0
            ws.cell(curr_row, 1, "")
            ws.merge_cells(start_row=curr_row, start_column=2, end_row=curr_row, end_column=6)
            sub_c = ws.cell(curr_row, 2, f"₩{subtotal:,}")
            for c in range(1, 7):
                cell = ws.cell(curr_row, c)
                cell.border = THIN_BORDER
                cell.fill = SUBTOTAL_FILL
            sub_c.font = Font(name=FONT_NAME, size=8.5)
            sub_c.alignment = Alignment(horizontal="right", vertical="center")
            curr_row += 1

    # Total row
    ws.row_dimensions[curr_row].height = 18.0
    ws.cell(curr_row, 1, "총  합  계")
    ws.merge_cells(start_row=curr_row, start_column=2, end_row=curr_row, end_column=6)
    tot_c = ws.cell(curr_row, 2, f"₩{ctx['total_items_amount']:,}")
    for c in range(1, 7):
        cell = ws.cell(curr_row, c)
        cell.border = THIN_BORDER
        cell.fill = TOTAL_FILL
        cell.font = Font(name=FONT_NAME, size=9, bold=True)
    ws.cell(curr_row, 1).alignment = Alignment(horizontal="center", vertical="center")
    tot_c.alignment = Alignment(horizontal="right", vertical="center")

def export_xlsx(ctx: Dict[str, Any], output_path: Union[str, Path], parts: Optional[List[str]] = None) -> str:
    if parts is None:
        parts = ["cover", "gapji", "eulji", "photos", "evidence"]

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    default_sheet = wb.active
    temp_dir = tempfile.mkdtemp(prefix="sc3_xlsx_")
    proj_name = ctx.get("project_name_single_line", "")

    try:
        # Exact sheet order: 간지 → 갑지 → 을지 → 공사사진첩 → 증빙
        if "cover" in parts:
            render_cover_sheet(wb, ctx)
        if "gapji" in parts:
            render_gapji_sheet(wb, ctx)
        if "eulji" in parts:
            render_eulji_sheet(wb, ctx)
        if "photos" in parts and ctx.get("site_photos"):
            pb_items, pb_cfg = build_photoboard_items(ctx["site_photos"], "site")
            ExcelExporter().export_to_workbook(
                wb, "공사사진첩", pb_items, project_name=proj_name, table_config=pb_cfg, temp_dir=temp_dir
            )
        if "evidence" in parts and ctx.get("evidence_photos"):
            pb_items, pb_cfg = build_photoboard_items(ctx["evidence_photos"], "evidence")
            ExcelExporter().export_to_workbook(
                wb, "증빙", pb_items, project_name=proj_name, table_config=pb_cfg, temp_dir=temp_dir
            )

        if default_sheet.title in wb.sheetnames and len(wb.sheetnames) > 1:
            wb.remove(default_sheet)

        wb.save(str(out_file))
    finally:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

    return str(out_file)
