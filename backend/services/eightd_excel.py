"""AIAG 8D／簡化5D 報表 — Excel 格式（openpyxl）"""
import math
from io import BytesIO
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from .eightd_sections import build_d_sections, build_meta_rows, report_title


def _thin_border():
    thin = Side(style='thin')
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def _hdr_font():
    return Font(name='微軟正黑體', size=11, bold=True, color='FFFFFF')


def _hdr_fill():
    return PatternFill(start_color='2B579A', end_color='2B579A', fill_type='solid')


def _lbl_fill():
    return PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')


def _cell(ws, row, col, value, bold=False, center=False, fill=None, border=True, wrap=False, font_size=10):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name='微軟正黑體', size=font_size, bold=bold)
    if center:
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=wrap)
    else:
        c.alignment = Alignment(vertical='center', wrap_text=wrap)
    if fill:
        c.fill = fill
    if border:
        c.border = _thin_border()
    return c


def generate_8d_excel(capa_data: dict) -> BytesIO:
    """從 CAPAService._to_dict() 回傳的 dict 產生 8D（或簡化5D）Excel 報表"""
    wb = Workbook()
    ws = wb.active
    ws.title = 'AIAG 8D 報表'

    # 欄寬設定
    col_widths = [6, 20, 50, 20, 15]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ── 標題列 ────────────────────────────────────────────────
    ws.row_dimensions[1].height = 30
    ws.merge_cells('A1:E1')
    c = ws.cell(row=1, column=1, value=report_title(capa_data))
    c.font = Font(name='微軟正黑體', size=16, bold=True, color='FFFFFF')
    c.alignment = Alignment(horizontal='center', vertical='center')
    c.fill = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')

    # ── 基本資訊 ──────────────────────────────────────────────
    row = 2
    meta = build_meta_rows(capa_data)
    ws.merge_cells(f'A{row}:E{row}')
    c2 = ws.cell(row=row, column=1, value='基本資訊')
    c2.font = _hdr_font()
    c2.fill = _hdr_fill()
    c2.alignment = Alignment(horizontal='left', vertical='center')
    c2.border = _thin_border()
    row += 1
    for label, val in meta:
        ws.merge_cells(f'A{row}:B{row}')
        _cell(ws, row, 1, label, bold=True, fill=_lbl_fill())
        ws.merge_cells(f'C{row}:E{row}')
        _cell(ws, row, 3, val)
        row += 1

    # 來源資訊
    src = capa_data.get('source_info') or {}
    if src:
        ws.merge_cells(f'A{row}:E{row}')
        c3 = ws.cell(row=row, column=1, value='來源資訊')
        c3.font = _hdr_font()
        c3.fill = _hdr_fill()
        c3.alignment = Alignment(horizontal='left', vertical='center')
        c3.border = _thin_border()
        row += 1
        for k, v in src.items():
            ws.merge_cells(f'A{row}:B{row}')
            _cell(ws, row, 1, k, bold=True, fill=_lbl_fill())
            ws.merge_cells(f'C{row}:E{row}')
            _cell(ws, row, 3, v or '')
            row += 1

    def section_header(title: str):
        nonlocal row
        ws.row_dimensions[row].height = 22
        ws.merge_cells(f'A{row}:E{row}')
        ch = ws.cell(row=row, column=1, value=title)
        ch.font = _hdr_font()
        ch.fill = _hdr_fill()
        ch.alignment = Alignment(horizontal='left', vertical='center')
        ch.border = _thin_border()
        row += 1

    def text_row(label: str, value: str):
        nonlocal row
        # 合併後的 C:E 欄約可放 40 個中文字，依行數估算列高
        lines = sum(max(1, math.ceil(len(part) / 40)) for part in (value or '').split('\n'))
        ws.row_dimensions[row].height = min(15 * lines, 120)
        ws.merge_cells(f'A{row}:B{row}')
        _cell(ws, row, 1, label, bold=True, fill=_lbl_fill())
        ws.merge_cells(f'C{row}:E{row}')
        _cell(ws, row, 3, value or '', wrap=True)
        row += 1

    for section in build_d_sections(capa_data):
        section_header(f'{section.title}（{section.title_en}）')
        for label, value in section.rows:
            text_row(label, value)

    # ── 頁尾 ──────────────────────────────────────────────────
    row += 1
    ws.merge_cells(f'A{row}:E{row}')
    cf = ws.cell(row=row, column=1, value=f'產出日期：{datetime.now().strftime("%Y-%m-%d %H:%M")}')
    cf.font = Font(name='微軟正黑體', size=9, italic=True, color='808080')
    cf.alignment = Alignment(horizontal='right')

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
