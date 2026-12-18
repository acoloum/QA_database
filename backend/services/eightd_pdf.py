"""AIAG 8D／簡化5D 報表 — PDF 格式（reportlab）"""
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os

from .eightd_sections import build_d_sections, build_meta_rows, report_title

# 顏色常數
CLR_DARK_BLUE  = colors.HexColor('#1F4E79')
CLR_MID_BLUE   = colors.HexColor('#2B579A')
CLR_LIGHT_BLUE = colors.HexColor('#D9E1F2')
CLR_GRAY       = colors.HexColor('#808080')

# 字型（嘗試多個路徑，找到就使用 CJK，否則 fallback Helvetica）
_FONT_NAME = 'Helvetica'

def _init_font():
    global _FONT_NAME
    candidates = [
        'C:/Windows/Fonts/msjh.ttc',
        'C:/Windows/Fonts/mingliu.ttc',
        'C:/Windows/Fonts/kaiu.ttf',
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont('CJK', path))
                _FONT_NAME = 'CJK'
                return
            except Exception:
                continue

_init_font()


def _fn() -> str:
    return _FONT_NAME


def _ps(size=9, bold=False, color=None, align='left') -> ParagraphStyle:
    """建立 ParagraphStyle"""
    alignment_map = {'left': 0, 'center': 1, 'right': 2}
    kwargs = {
        'fontName': _fn(),
        'fontSize': size,
        'leading':  size + 4,
        'alignment': alignment_map.get(align, 0),
    }
    if bold:
        kwargs['fontName'] = _fn()  # reportlab TTFont 不支援 bold variant，維持同字型
    if color:
        kwargs['textColor'] = color
    return ParagraphStyle(f'ps_{size}_{align}', **kwargs)


def _section_table(title: str, rows: list) -> Table:
    """建立含標題列的雙欄 Table"""
    fn = _fn()
    title_style = _ps(size=10, color=colors.white)
    label_style = _ps(size=9,  color=CLR_DARK_BLUE)
    val_style   = _ps(size=9)

    data = [[Paragraph(title, title_style), '']]
    for label, val in rows:
        data.append([
            Paragraph(str(label), label_style),
            Paragraph(str(val or ''), val_style),
        ])

    col_widths = [50 * mm, 120 * mm]
    t = Table(data, colWidths=col_widths)
    n = len(data)
    t.setStyle(TableStyle([
        ('BACKGROUND',    (0, 0), (1, 0),     CLR_MID_BLUE),
        ('SPAN',          (0, 0), (1, 0)),
        ('FONTNAME',      (0, 0), (1, 0),     fn),
        ('FONTSIZE',      (0, 0), (1, 0),     11),
        ('TOPPADDING',    (0, 0), (-1, -1),   4),
        ('BOTTOMPADDING', (0, 0), (-1, -1),   4),
        ('LEFTPADDING',   (0, 0), (-1, -1),   6),
        ('RIGHTPADDING',  (0, 0), (-1, -1),   6),
        ('BACKGROUND',    (0, 1), (0, n - 1), CLR_LIGHT_BLUE),
        ('GRID',          (0, 0), (-1, -1),   0.5, colors.HexColor('#BBBBBB')),
        ('VALIGN',        (0, 0), (-1, -1),   'TOP'),
    ]))
    return t


def generate_8d_pdf(capa_data: dict) -> BytesIO:
    """從 CAPAService._to_dict() 回傳的 dict 產生 8D（或簡化5D）PDF 報表"""
    buf = BytesIO()
    fn  = _fn()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"{report_title(capa_data)} {capa_data.get('no', '')}",
    )

    story = []

    # ── 封面標題 ──────────────────────────────────────────────
    title_table = Table(
        [[Paragraph(report_title(capa_data), _ps(size=16, color=colors.white))]],
        colWidths=[170 * mm],
    )
    title_table.setStyle(TableStyle([
        ('BACKGROUND',    (0, 0), (-1, -1), CLR_DARK_BLUE),
        ('TOPPADDING',    (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING',   (0, 0), (-1, -1), 10),
    ]))
    story.append(title_table)
    story.append(Spacer(1, 4 * mm))

    # ── 基本資訊 ──────────────────────────────────────────────
    src = capa_data.get('source_info') or {}
    meta_rows = build_meta_rows(capa_data) + [(k, v or '') for k, v in src.items()]
    story.append(_section_table('基本資訊 / Header', meta_rows))
    story.append(Spacer(1, 3 * mm))

    for section in build_d_sections(capa_data):
        story.append(_section_table(f'{section.title} {section.title_en}', section.rows))
        story.append(Spacer(1, 3 * mm))
    story.append(Spacer(1, 2 * mm))

    # ── 頁尾 ──────────────────────────────────────────────────
    story.append(Paragraph(
        f'產出日期：{datetime.now().strftime("%Y-%m-%d %H:%M")}　｜　QMS 系統自動產出',
        _ps(size=8, color=CLR_GRAY, align='right'),
    ))

    doc.build(story)
    buf.seek(0)
    return buf
