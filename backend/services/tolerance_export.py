"""廠商公差匯出 — 給品保人員印出來在現場查詢用的版面。

版面：
- 第一個分頁「目錄」：閱讀說明、篩選條件，以及各廠商分頁的超連結。
- 每家廠商一個分頁；一個產品（材質＋規格）一列，各量測項目各占一欄。
- 量測項目儲存格分兩行：上行粗體是「允收範圍」，量測值可直接比對；
  下行小字是標準值與公差，方便對照圖面。主要／關鍵特性加 ★ 與淡黃底。
- 版面設定為 A4 橫向、寬度縮成一頁、每頁重複表頭並加頁碼。
- 分頁由程式算好寫死（固定縮放比例＋手動分頁＋各分頁指定起始頁碼），
  目錄才能標出每家廠商、每段規格印在整本的第幾頁。

允收範圍的換算規則與巡檢／SPC 的判定一致：
- 有尺寸上下限時，直接視為絕對界限。
- 否則以「標準值 ± |公差|」換算；明細沒填標準值時，改用規格字串解析出的名義值
  （parse_spec_nominals，與巡檢判定相同）。
- 不分規格的通用公差沒有標準值可換算，只列出公差。
- 尺寸上下限與公差都有填的明細（通用公差依厚度區間分檔），尺寸上下限是「適用尺寸」，
  以公差為主、適用尺寸列在下行。
"""
import math
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.worksheet import Worksheet

from ..models import VendorToleranceDetail, VendorToleranceMain
from ..utils import parse_spec_nominals

# 量測項目欄的固定順序；未列出的項目依名稱排在最後
ITEM_ORDER = (
    '外徑', '內徑', '厚度', '同心度', '真圓度', '外徑真圓度', '內徑真圓度', '真直度',
    '長度', '重量', '韋伯氏硬度', '洛氏硬度', '抗拉強度', '降伏強度', '伸長率',
    'EC值', 'Fe含量', '鐵含量', '含氫量',
)
# 形位公差：下限 0 沒有意義，界限寫成「≤ 上限」
FORM_ITEMS = frozenset({'同心度', '真圓度', '外徑真圓度', '內徑真圓度', '真直度'})
# 以 mm 為單位時不在儲存格重複標示單位
_DEFAULT_UNITS = frozenset({'', 'mm'})
_IMPORTANT_CLASSES = frozenset({'關鍵', '主要'})

SHARED_SHEET_NAME = '共用（未指定廠商）'
GENERAL_SPEC_LABEL = '通用（不分規格）'
INDEX_SHEET_NAME = '目錄'
_MAX_DECIMALS = 4

_FONT_NAME = '微軟正黑體'
_THIN = Side(style='thin', color='808080')
_MEDIUM = Side(style='medium', color='000000')
_HEADER_FILL = PatternFill('solid', fgColor='D9E1F2')
_ZEBRA_FILL = PatternFill('solid', fgColor='F2F2F2')
_IMPORTANT_FILL = PatternFill('solid', fgColor='FFF2CC')
_CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True)
_LEFT = Alignment(horizontal='left', vertical='center', wrap_text=True)

_MAIN_LINE_FONT = InlineFont(rFont=_FONT_NAME, sz=12, b=True)
_SUB_LINE_FONT = InlineFont(rFont=_FONT_NAME, sz=9, color='595959')


# ── 界限文字 ────────────────────────────────────────────────
@dataclass(frozen=True)
class LimitText:
    """一個量測項目在儲存格中的兩行文字。"""
    main: str
    sub: str = ''


def _dec(value) -> Optional[Decimal]:
    return None if value is None else Decimal(str(value))


def _decimals(*values: Optional[Decimal]) -> int:
    """取各值有效小數位數的最大值，換算結果以此位數顯示，避免 28.849999 之類的浮點尾數。"""
    places = 0
    for v in values:
        if v is None:
            continue
        exponent = v.normalize().as_tuple().exponent
        if isinstance(exponent, int) and exponent < 0:
            places = max(places, -exponent)
    return min(places, _MAX_DECIMALS)


def _fixed(value: Decimal, places: int) -> str:
    return f'{value:.{places}f}'


def _plain(value: Decimal) -> str:
    """去掉多餘的 0：28.7000 → 28.7、4.0 → 4。"""
    text = format(value.normalize(), 'f')
    return '0' if text in ('-0', '') else text


def _range_text(low: Optional[Decimal], high: Optional[Decimal], places: int) -> str:
    if low is not None and high is not None:
        return f'{_fixed(low, places)} ~ {_fixed(high, places)}'
    if high is not None:
        return f'≤ {_fixed(high, places)}'
    if low is not None:
        return f'≥ {_fixed(low, places)}'
    return ''


def _tolerance_text(tol_min: Optional[Decimal], tol_max: Optional[Decimal]) -> str:
    lower = abs(tol_min) if tol_min is not None else None
    upper = abs(tol_max) if tol_max is not None else None
    if lower is not None and upper is not None:
        if lower == upper and upper != 0:
            return f'±{_plain(upper)}'
        return f'+{_plain(upper)}/-{_plain(lower)}'
    if upper is not None:
        return f'+{_plain(upper)}'
    if lower is not None:
        return f'-{_plain(lower)}'
    return ''


def _with_unit(text: str, unit: str) -> str:
    return f'{text} {unit}' if text and unit not in _DEFAULT_UNITS else text


def describe_limit(detail: VendorToleranceDetail, spec: Optional[str]) -> LimitText:
    """把一筆公差明細換算成現場看得懂的兩行文字。"""
    item = (detail.item or '').strip()
    unit = (detail.unit or '').strip()
    dim_min, dim_max = _dec(detail.dim_min), _dec(detail.dim_max)
    tol_min, tol_max = _dec(detail.tolerance_min), _dec(detail.tolerance_max)
    has_dim = dim_min is not None or dim_max is not None
    has_tol = tol_min is not None or tol_max is not None

    if has_dim and not has_tol:
        # 絕對界限（硬度、機械性質、形位公差等）
        if item in FORM_ITEMS and dim_min == 0:
            dim_min = None
        places = _decimals(dim_min, dim_max)
        return LimitText(_with_unit(_range_text(dim_min, dim_max, places), unit))

    if not has_tol:
        # 只有標準值、沒有任何界限
        std = _dec(detail.std_val)
        return LimitText(_with_unit(f'標準 {_plain(std)}', unit) if std is not None else '')

    # 公差型：標準值優先取明細，沒填就用規格字串解析出的名義值
    std = _dec(detail.std_val) if detail.std_val else None
    if std is None:
        nominal = parse_spec_nominals(spec).get(item)
        std = _dec(nominal) if nominal else None

    tolerance = _tolerance_text(tol_min, tol_max)
    applies_to = ''
    if has_dim:
        places = _decimals(dim_min, dim_max)
        applies_to = f'適用尺寸 {_range_text(dim_min, dim_max, places)}'

    if std is None:
        if item in FORM_ITEMS and tol_max is not None and not tol_min:
            # 形位公差只登錄上限（巡檢判定同樣視為 0 ~ 上限）
            places = _decimals(tol_max)
            return LimitText(_with_unit(f'≤ {_fixed(abs(tol_max), places)}', unit), applies_to)
        # 通用公差：沒有標準值可換算
        sub = applies_to or '依產品規格的標準值'
        return LimitText(_with_unit(tolerance, unit), sub)

    low = std - abs(tol_min) if tol_min is not None else None
    high = std + abs(tol_max) if tol_max is not None else None
    places = _decimals(std, tol_min, tol_max)
    sub = f'{_plain(std)} {tolerance}'
    if applies_to:
        sub = f'{sub}（{applies_to}）'
    return LimitText(_with_unit(_range_text(low, high, places), unit), sub)


# ── 資料整理 ────────────────────────────────────────────────
def _item_key(detail: VendorToleranceDetail) -> str:
    item = (detail.item or '').strip() or '（未命名）'
    position = (detail.position or '').strip()
    return f'{item}（{position}）' if position else item


def _item_sort_key(key: str) -> Tuple[int, str]:
    base = key.split('（', 1)[0]
    try:
        return (ITEM_ORDER.index(base), key)
    except ValueError:
        return (len(ITEM_ORDER), key)


_NUMBER = re.compile(r'\d+(?:\.\d+)?')


def _product_sort_key(main: VendorToleranceMain):
    spec = (main.spec or '').strip()
    numbers = tuple(float(n) for n in _NUMBER.findall(spec))
    return ((main.material or '').strip(), bool(spec), numbers, spec, main.id)


def _vendor_label(main: VendorToleranceMain) -> str:
    if main.vendor_id is None or main.vendor is None:
        return SHARED_SHEET_NAME
    return (main.vendor.name or '').strip() or f'廠商 #{main.vendor_id}'


def _sheet_title(label: str, used: set) -> str:
    """工作表名稱不可含 []:*?/\\、不可以單引號開頭或結尾，長度上限 31，且不可重複。"""
    base = re.sub(r'[\[\]:*?/\\]', '_', label)[:31].strip("'") or '未命名'
    title, n = base, 2
    while title in used:
        suffix = f'_{n}'
        title = base[:31 - len(suffix)] + suffix
        n += 1
    used.add(title)
    return title


def _notes_text(main: VendorToleranceMain, details: Sequence[VendorToleranceDetail]) -> str:
    """主檔備註在前；明細備註與主檔相同者略過，其餘註明是哪些項目的備註。"""
    main_note = (main.note or '').strip()
    by_note: Dict[str, List[str]] = {}
    for d in details:
        note = (d.note or '').strip()
        if note and note != main_note:
            by_note.setdefault(note, []).append((d.item or '').strip())
    lines = [main_note] if main_note else []
    lines += [f'{"／".join(items)}：{note}' for note, items in by_note.items()]
    return '\n'.join(lines)


# ── 工作表輸出 ──────────────────────────────────────────────
def _put(sheet: Worksheet, row: int, column: int, value=None):
    """寫入儲存格並防止公式注入：openpyxl 會把以 '=' 開頭的字串寫成公式，
    廠商名稱、材質、規格、備註等使用者輸入的文字一律強制以文字型別寫入。"""
    cell = sheet.cell(row=row, column=column, value=value)
    if isinstance(value, str) and value.startswith('='):
        cell.data_type = 's'
    return cell


def _sheet_link(coordinate: str, sheet_title: str, target: str = 'A1') -> Hyperlink:
    """活頁簿內部連結（跳到指定分頁的儲存格）；分頁名稱中的單引號依 Excel 參照語法重複一次。"""
    escaped = sheet_title.replace("'", "''")
    return Hyperlink(ref=coordinate, location=f"'{escaped}'!{target}")


def _display_len(text: str) -> int:
    """估算顯示寬度：全形（中文）字元算 2，半形算 1。"""
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)


def _column_width(header: str, main_lines: Iterable[str], sub_lines: Iterable[str],
                  minimum: float = 8, maximum: float = 20) -> float:
    """依表頭與內容估算欄寬（12pt 粗體主行、9pt 副行），讓欄位只占需要的寬度，
    項目多的廠商才不會整頁被縮得太小。"""
    width = _display_len(header) * 1.1 + 2
    for line in main_lines:
        width = max(width, _display_len(line) * 1.25 + 2)
    for line in sub_lines:
        width = max(width, _display_len(line) * 0.8 + 2)
    return max(minimum, min(maximum, round(width, 1)))


def _font(size=11, bold=False, color='000000', underline=None) -> Font:
    return Font(name=_FONT_NAME, size=size, bold=bold, color=color, underline=underline)


# ── 列印分頁 ────────────────────────────────────────────────
# 目錄要標出每家廠商、每段規格印在第幾頁，分頁就不能交給 Excel 自動決定（縮放比例
# 會隨欄寬變動、換頁位置也不可預期）。這裡依欄寬算出固定縮放比例、依列高算好換頁位置
# 寫成手動分頁，各分頁再指定起始頁碼：整本印出或只印單一分頁，頁尾頁碼都與目錄一致。
# 欄寬與列高都是估算，所以兩個方向都留餘裕：寧可每頁少印幾列、字小一點，也不能讓
# Excel 自己多插一頁（之後的頁碼會全部錯開）或把欄位擠到另一頁。
_A4_SHORT_PT, _A4_LONG_PT = 595.28, 841.89
_MARGIN_SIDE, _MARGIN_TOP, _MARGIN_BOTTOM = 0.4, 0.6, 0.75   # 英吋
_PT_PER_WIDTH_UNIT = 7 * 0.75    # 欄寬 1 單位 ≈ 預設字型（Calibri 11）一個數字寬 7px
_WIDTH_SAFETY = 0.92
_HEIGHT_SAFETY = 0.93


def _print_scale(widths: Iterable[float], landscape: bool) -> int:
    """整頁寬度縮成一頁所需的縮放比例（%）。"""
    page_width = (_A4_LONG_PT if landscape else _A4_SHORT_PT) - 2 * _MARGIN_SIDE * 72
    content = sum(widths) * _PT_PER_WIDTH_UNIT
    return max(10, min(100, math.floor(page_width / content * 100 * _WIDTH_SAFETY)))


def _usable_height(landscape: bool, scale: int) -> float:
    """一頁可放的列高總和（未縮放前的 pt）。"""
    page_height = (_A4_SHORT_PT if landscape else _A4_LONG_PT) - (_MARGIN_TOP + _MARGIN_BOTTOM) * 72
    return page_height * _HEIGHT_SAFETY * 100 / scale


def _paginate(heights: Sequence[float], first_capacity: float, rest_capacity: float) -> List[List[int]]:
    """依列高把資料列分頁，回傳每頁的列索引；單列就超過一頁高時自成一頁。"""
    pages: List[List[int]] = []
    current: List[int] = []
    used, capacity = 0.0, first_capacity
    for i, height in enumerate(heights):
        if current and used + height > capacity:
            pages.append(current)
            current, used, capacity = [], 0.0, rest_capacity
        current.append(i)
        used += height
    if current or not pages:
        pages.append(current)
    return pages


def _apply_page_breaks(sheet: Worksheet, scale: int, pages: List[List[int]], first_row: int) -> None:
    """固定縮放比例並在每頁最後一列之後插入手動分頁（first_row 是索引 0 所在的列號）。"""
    sheet.page_setup.scale = scale
    for page in pages[:-1]:
        sheet.row_breaks.append(Break(id=first_row + page[-1]))


def _setup_print(sheet: Worksheet, landscape: bool) -> None:
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.orientation = 'landscape' if landscape else 'portrait'
    sheet.print_options.horizontalCentered = True
    sheet.page_margins.left = sheet.page_margins.right = _MARGIN_SIDE
    sheet.page_margins.top = _MARGIN_TOP
    sheet.page_margins.bottom = _MARGIN_BOTTOM
    sheet.page_margins.footer = 0.3


def _number_pages(sheet: Worksheet, first_page: int, total: int, footer_left: str, today: str) -> None:
    """指定分頁的起始頁碼，頁尾頁碼即為整本的頁碼。"""
    sheet.page_setup.firstPageNumber = first_page
    sheet.page_setup.useFirstPageNumber = True
    sheet.oddFooter.left.text = footer_left
    sheet.oddFooter.center.text = f'第 &P 頁／共 {total} 頁'
    sheet.oddFooter.right.text = f'匯出日期 {today}'


def _limit_cell_value(text: LimitText, important: bool):
    main = f'★ {text.main}' if important and text.main else text.main
    if not text.sub:
        return main
    return CellRichText(TextBlock(_MAIN_LINE_FONT, main), TextBlock(_SUB_LINE_FONT, f'\n{text.sub}'))


@dataclass
class _VendorSheet:
    """寫好的廠商分頁，供目錄列出頁碼與各頁內容。"""
    label: str
    sheet: Worksheet
    count: int
    pages: List[List[Tuple[str, str]]]   # 每頁的（材質, 規格）
    page_rows: List[int]                 # 每頁第一筆資料的列號，目錄點頁碼時跳過去
    first_page: int = 0                  # 整本中的起始頁碼，排好目錄後才知道


_VENDOR_TITLE_HEIGHT, _VENDOR_LEGEND_HEIGHT, _HEADER_HEIGHT = 28, 18, 24


def _write_vendor_sheet(sheet: Worksheet, label: str, mains: List[VendorToleranceMain],
                        index_title: str) -> _VendorSheet:
    rows = []
    item_keys: set = set()
    for main in sorted(mains, key=_product_sort_key):
        details = sorted(main.details, key=lambda d: d.id)
        cells: Dict[str, Tuple[List[LimitText], bool]] = {}
        for d in details:
            key = _item_key(d)
            item_keys.add(key)
            texts, important = cells.get(key, ([], False))
            texts.append(describe_limit(d, main.spec))
            cells[key] = (texts, important or (d.characteristic_class or '') in _IMPORTANT_CLASSES)
        rows.append((main, cells, _notes_text(main, details)))

    items = sorted(item_keys, key=_item_sort_key)
    headers = ['材質', '規格', *items, '備註']
    item_widths = []
    for key in items:
        texts = [t for _, cells, _ in rows for t in cells.get(key, ([], False))[0]]
        item_widths.append(_column_width(key, (f'★ {t.main}' for t in texts), (t.sub for t in texts)))
    materials = [(m.material or '').strip() for m, _, _ in rows]
    specs = [(m.spec or '').strip() or GENERAL_SPEC_LABEL for m, _, _ in rows]
    # 整頁都沒有備註時收窄備註欄，把版面留給量測項目
    note_width = 28 if any(notes for _, _, notes in rows) else 10
    widths = [_column_width('材質', materials, ()), _column_width('規格', specs, (), maximum=22),
              *item_widths, note_width]
    last_col = len(headers)

    # 標題、說明列
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(last_col - 1, 1))
    title = _put(sheet, row=1, column=1, value=f'{label}　公差一覽')
    title.font = _font(16, bold=True)
    title.alignment = Alignment(vertical='center')
    back = sheet.cell(row=1, column=last_col, value='← 回目錄')
    back.hyperlink = _sheet_link(back.coordinate, index_title)
    back.font = _font(10, color='0563C1', underline='single')
    back.alignment = Alignment(horizontal='right', vertical='center')
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col)
    sheet.cell(row=2, column=1, value=(
        f'共 {len(rows)} 筆　｜　上行粗體：允收範圍（量測值落在範圍內即合格）　'
        f'下行小字：標準值與公差　｜　★ 黃底：主要特性'
    )).font = _font(10, color='595959')
    sheet.row_dimensions[1].height = _VENDOR_TITLE_HEIGHT
    sheet.row_dimensions[2].height = _VENDOR_LEGEND_HEIGHT

    header_row = 3
    for col, (text, width) in enumerate(zip(headers, widths), start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width
        cell = _put(sheet, row=header_row, column=col, value=text)
        cell.font = _font(12, bold=True)
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = Border(left=_THIN, right=_THIN, top=_MEDIUM, bottom=_MEDIUM)
    sheet.row_dimensions[header_row].height = _HEADER_HEIGHT

    heights: List[float] = []
    previous_material = None
    for offset, (main, cells, notes) in enumerate(rows):
        r = header_row + 1 + offset
        material = (main.material or '').strip()
        # 換材質時加粗上框線，讓同材質的產品在紙本上自成一組
        top = _MEDIUM if previous_material is not None and material != previous_material else _THIN
        previous_material = material
        border = Border(left=_THIN, right=_THIN, top=top, bottom=_THIN)
        zebra = _ZEBRA_FILL if offset % 2 else None

        spec = (main.spec or '').strip() or GENERAL_SPEC_LABEL
        values = [material, spec]
        fills: List[Optional[PatternFill]] = [zebra, zebra]
        two_lines = False
        for key in items:
            texts, important = cells.get(key, ([], False))
            if not texts:
                values.append(None)
                fills.append(zebra)
                continue
            if len(texts) == 1:
                values.append(_limit_cell_value(texts[0], important))
                two_lines = two_lines or bool(texts[0].sub)
            else:
                # 同一項目登錄多筆（罕見）：逐筆換行列出
                values.append('\n'.join(t.main for t in texts))
                two_lines = True
            fills.append(_IMPORTANT_FILL if important else zebra)
        values.append(notes or None)
        fills.append(zebra)

        for col, (value, fill) in enumerate(zip(values, fills), start=1):
            cell = _put(sheet, row=r, column=col, value=value)
            cell.border = border
            if fill is not None:
                cell.fill = fill
            if col == last_col:
                cell.font = _font(10)
                cell.alignment = _LEFT
            else:
                cell.font = _font(12, bold=True)
                cell.alignment = _CENTER

        # openpyxl 不會自動調整列高，依內容行數估算
        note_lines = sum(max(1, math.ceil(len(line) / 13)) for line in notes.split('\n')) if notes else 1
        heights.append(max(36 if two_lines else 22, note_lines * 14 + 6))
        sheet.row_dimensions[r].height = heights[-1]

    first_data_row = header_row + 1
    sheet.freeze_panes = f'C{first_data_row}'
    sheet.print_title_rows = f'{header_row}:{header_row}'
    _setup_print(sheet, landscape=True)
    scale = _print_scale(widths, landscape=True)
    usable = _usable_height(landscape=True, scale=scale)
    pages = _paginate(
        heights,
        first_capacity=usable - _VENDOR_TITLE_HEIGHT - _VENDOR_LEGEND_HEIGHT - _HEADER_HEIGHT,
        rest_capacity=usable - _HEADER_HEIGHT,   # 第二頁起只重複表頭
    )
    _apply_page_breaks(sheet, scale, pages, first_data_row)
    products = list(zip(materials, specs))
    return _VendorSheet(
        label=label, sheet=sheet, count=len(rows),
        pages=[[products[i] for i in page] for page in pages],
        page_rows=[1] + [first_data_row + page[0] for page in pages[1:]],
    )


def _filter_summary(filters: Dict[str, str]) -> str:
    parts = []
    if filters.get('vendor'):
        parts.append(f'廠商：{filters["vendor"]}')
    if filters.get('material'):
        parts.append(f'材質含「{filters["material"]}」')
    if filters.get('spec'):
        parts.append(f'規格含「{filters["spec"]}」')
    return '、'.join(parts) if parts else '全部'


_GUIDE = (
    '頁碼與每頁頁尾的頁碼相同：依下表找到廠商與規格，直接翻到該頁。',
    '每家廠商一個分頁；在 Excel 中點廠商名稱可跳到該分頁，點頁碼可跳到該頁。',
    '每個產品（材質＋規格）一列，各量測項目各占一欄；同材質依規格由小到大排列。',
    '儲存格上行粗體是允收範圍（量測值在範圍內即合格），下行小字是標準值與公差。',
    '規格為「通用（不分規格）」者，允收範圍＝產品規格的標準值加減公差。',
    '★ 與黃底表示主要特性，量測時請特別注意。',
    f'「{SHARED_SHEET_NAME}」分頁的公差適用所有廠商，該廠商沒有專屬公差時採用。',
)
_INDEX_HEADERS = ('廠商（點選前往）', '筆數', '頁碼', '該頁的材質／規格')
_INDEX_WIDTHS = (22, 7, 7, 64)
_NO_MATERIAL = '（未填材質）'
_LINK_COLOR = '0563C1'


def _wrap_lines(text: str, width: float, font_size: float) -> int:
    """估算文字在欄寬內折成幾行（半形字元約占 font_size × 0.115 個欄寬單位，留些餘裕）。"""
    capacity = max(1.0, width / (font_size * 0.115))
    return sum(max(1, math.ceil(_display_len(line) / capacity)) for line in text.split('\n'))


def _page_summary(products: Sequence[Tuple[str, str]]) -> str:
    """一頁的內容：依材質分行，列出該頁第一個到最後一個規格。"""
    groups: List[Tuple[str, List[str]]] = []
    for material, spec in products:
        if groups and groups[-1][0] == material:
            groups[-1][1].append(spec)
        else:
            groups.append((material, [spec]))
    lines = []
    for material, specs in groups:
        name = material or _NO_MATERIAL
        if len(specs) == 1:
            lines.append(f'{name}：{specs[0]}')
        elif specs[0] == specs[-1]:
            lines.append(f'{name}：{specs[0]}（{len(specs)} 筆）')
        else:
            lines.append(f'{name}：{specs[0]} ～ {specs[-1]}（{len(specs)} 筆）')
    return '\n'.join(lines)


@dataclass
class _IndexEntry:
    vendor: _VendorSheet
    page: int        # 該廠商的第幾頁（從 0 起算）
    text: str
    height: float


def _index_entries(vendors: Sequence[_VendorSheet]) -> List[_IndexEntry]:
    entries = []
    for vendor in vendors:
        # 廠商名稱欄以加上「（續）」的長度估算，跨頁接續時才不會被截字
        name_lines = _wrap_lines(f'{vendor.label}（續）', _INDEX_WIDTHS[0], 12)
        for page, products in enumerate(vendor.pages):
            text = _page_summary(products)
            text_lines = _wrap_lines(text, _INDEX_WIDTHS[3], 10)
            height = max(24, text_lines * 14 + 8, name_lines * 17 + 6)
            entries.append(_IndexEntry(vendor, page, text, height))
    return entries


def _write_index_sheet(sheet: Worksheet, today: str, filters: Dict[str, str],
                       vendors: Sequence[_VendorSheet]) -> int:
    """寫目錄，並依目錄本身的頁數排好各廠商分頁的起始頁碼；回傳整本的總頁數。"""
    for col, width in enumerate(_INDEX_WIDTHS, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    last_col = len(_INDEX_WIDTHS)
    full_width = sum(_INDEX_WIDTHS)

    # 每一列都指定列高：沒指定的列 Excel 會依字型自動調整，分頁就算不準
    sheet['A1'] = '廠商公差一覽（現場查詢用）'
    sheet['A1'].font = _font(18, bold=True)
    sheet.row_dimensions[1].height = 32
    _put(sheet, row=2, column=1, value=f'匯出日期：{today}　　篩選條件：{_filter_summary(filters)}'
         ).font = _font(11, color='595959')
    sheet.row_dimensions[2].height = 20
    sheet.row_dimensions[3].height = 10
    sheet.cell(row=4, column=1, value='閱讀說明').font = _font(12, bold=True)
    sheet.row_dimensions[4].height = 22

    row = 4
    for line in _GUIDE:
        row += 1
        text = f'・{line}'
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
        cell = sheet.cell(row=row, column=1, value=text)
        cell.font = _font(11)
        cell.alignment = Alignment(vertical='center', wrap_text=True)
        sheet.row_dimensions[row].height = _wrap_lines(text, full_width, 11) * 16 + 4
    row += 1
    sheet.row_dimensions[row].height = 10

    header_row = row + 1
    for col, text in enumerate(_INDEX_HEADERS, start=1):
        cell = sheet.cell(row=header_row, column=col, value=text)
        cell.font = _font(12, bold=True)
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = Border(left=_THIN, right=_THIN, top=_MEDIUM, bottom=_MEDIUM)
    sheet.row_dimensions[header_row].height = _HEADER_HEIGHT
    first_row = header_row + 1

    entries = _index_entries(vendors)
    if not entries:
        sheet.merge_cells(start_row=first_row, start_column=1, end_row=first_row, end_column=last_col)
        sheet.cell(row=first_row, column=1, value='查無符合條件的公差資料').font = _font(12)
        sheet.row_dimensions[first_row].height = 24

    # 先排目錄自己的分頁，才知道廠商分頁從第幾頁開始
    scale = _print_scale(_INDEX_WIDTHS, landscape=False)
    usable = _usable_height(landscape=False, scale=scale)
    fixed = sum(sheet.row_dimensions[r].height for r in range(1, first_row))
    pages = _paginate([e.height for e in entries], usable - fixed, usable - _HEADER_HEIGHT)
    next_page = len(pages) + 1
    for vendor in vendors:
        vendor.first_page = next_page
        next_page += len(vendor.pages)
    total = next_page - 1

    page_starts = {page[0] for page in pages[1:] if page}
    for i, entry in enumerate(entries):
        r = first_row + i
        vendor, first_of_vendor = entry.vendor, entry.page == 0
        title = vendor.sheet.title

        # 廠商名稱只寫在第一列；目錄換頁時在新頁第一列補上「（續）」
        if first_of_vendor or i in page_starts:
            name = _put(sheet, row=r, column=1,
                        value=vendor.label if first_of_vendor else f'{vendor.label}（續）')
            name.hyperlink = _sheet_link(name.coordinate, title)
            name.font = (_font(12, bold=True, color=_LINK_COLOR, underline='single') if first_of_vendor
                         else _font(10, color=_LINK_COLOR, underline='single'))
            name.alignment = Alignment(vertical='center', wrap_text=True)
        if first_of_vendor:
            count = sheet.cell(row=r, column=2, value=vendor.count)
            count.font = _font(12)
            count.alignment = _CENTER
        page_cell = sheet.cell(row=r, column=3, value=vendor.first_page + entry.page)
        page_cell.hyperlink = _sheet_link(page_cell.coordinate, title, f'A{vendor.page_rows[entry.page]}')
        page_cell.font = _font(14, bold=True, color=_LINK_COLOR, underline='single')
        page_cell.alignment = _CENTER
        text = _put(sheet, row=r, column=4, value=entry.text)
        text.font = _font(10)
        text.alignment = _LEFT

        # 換廠商時加粗上框線，同一廠商的各頁自成一組
        top = _MEDIUM if first_of_vendor and i > 0 else _THIN
        for col in range(1, last_col + 1):
            sheet.cell(row=r, column=col).border = Border(left=_THIN, right=_THIN, top=top, bottom=_THIN)
        sheet.row_dimensions[r].height = entry.height

    sheet.freeze_panes = f'A{first_row}'
    sheet.print_title_rows = f'{header_row}:{header_row}'
    _setup_print(sheet, landscape=False)
    _apply_page_breaks(sheet, scale, pages, first_row)
    _number_pages(sheet, 1, total, '廠商公差一覽', today)
    return total


def build_tolerance_workbook(mains: Sequence[VendorToleranceMain],
                             filters: Optional[Dict[str, str]] = None,
                             today: Optional[date] = None) -> BytesIO:
    """產生現場查詢用的公差 Excel；mains 需已載入 vendor 與 details。"""
    today_text = (today or date.today()).strftime('%Y-%m-%d')
    by_vendor: Dict[str, List[VendorToleranceMain]] = {}
    for main in mains:
        by_vendor.setdefault(_vendor_label(main), []).append(main)
    # 產品多的廠商排前面；共用公差放最後
    order = sorted(by_vendor, key=lambda v: (v == SHARED_SHEET_NAME, -len(by_vendor[v]), v))

    workbook = Workbook()
    index = workbook.active
    index.title = INDEX_SHEET_NAME
    used_titles = {INDEX_SHEET_NAME}

    vendor_sheets = []
    for label in order:
        sheet = workbook.create_sheet(_sheet_title(label, used_titles))
        vendor_sheets.append(_write_vendor_sheet(sheet, label, by_vendor[label], INDEX_SHEET_NAME))

    total = _write_index_sheet(index, today_text, filters or {}, vendor_sheets)
    for vendor in vendor_sheets:
        _number_pages(vendor.sheet, vendor.first_page, total, vendor.label, today_text)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
