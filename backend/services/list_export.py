"""列表匯出共用工具 — 把已篩選的清單寫成單一工作表的 Excel。

NCMR、CAPA、客訴三個列表頁的「匯出 Excel」共用這裡：
- 匯出套用與列表相同的篩選條件，但不分頁，因此以 EXPORT_MAX_ROWS 設上限，
  超過時要求使用者縮小篩選範圍，避免一次把整張表載入記憶體。
- 使用 openpyxl write_only 模式逐列寫入。
"""
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Any, Iterable, Sequence

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..errors import APIError

EXPORT_MAX_ROWS = 10000

XLSX_MIMETYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

_HEADER_FONT = Font(bold=True, color='FFFFFF')
_HEADER_FILL = PatternFill('solid', fgColor='4472C4')
_HEADER_ALIGN = Alignment(horizontal='center', vertical='center')


def ensure_export_size(total: int) -> None:
    """筆數超過上限時拒絕匯出（422），請使用者先縮小篩選範圍。"""
    if total > EXPORT_MAX_ROWS:
        raise APIError(
            f'符合條件的資料共 {total} 筆，超過單次匯出上限 {EXPORT_MAX_ROWS} 筆，請縮小篩選範圍',
            code='EXPORT_TOO_LARGE',
            status_code=422,
            details={'total': total, 'limit': EXPORT_MAX_ROWS},
        )


def _cell_value(value: Any) -> Any:
    """把序列化後的值轉成 Excel 儲存格能直接呈現的型別。"""
    if value is None:
        return ''
    if isinstance(value, bool):
        return '是' if value else '否'
    if isinstance(value, datetime):
        # 模型的 DateTime 欄位以 utc_now 寫入、存成不含時區的 UTC；轉成伺服器當地時間再輸出
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone().strftime('%Y-%m-%d %H:%M')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, (list, tuple)):
        return '、'.join(str(v) for v in value if v not in (None, ''))
    return value


def _data_cell(sheet, value: Any) -> Any:
    """防止公式注入：openpyxl 會把以 '=' 開頭的字串寫成公式，
    使用者輸入的自由文字（不良描述、回覆內容等）一律強制以文字型別寫入。"""
    if isinstance(value, str) and value.startswith('='):
        cell = WriteOnlyCell(sheet, value=value)
        cell.data_type = 's'
        return cell
    return value


def build_list_workbook(
    sheet_title: str,
    columns: Sequence[tuple[str, int]],
    rows: Iterable[Sequence[Any]],
) -> BytesIO:
    """產生單一工作表的 xlsx。

    columns：(標題, 欄寬) 的序列；rows：與 columns 等長的值序列。
    """
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(sheet_title)
    for index, (_, width) in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = 'A2'

    header = []
    for title, _ in columns:
        cell = WriteOnlyCell(sheet, value=title)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _HEADER_ALIGN
        header.append(cell)
    sheet.append(header)

    for row in rows:
        sheet.append([_data_cell(sheet, _cell_value(v)) for v in row])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def export_filename(prefix: str) -> str:
    """下載檔名：<前綴>_<YYYYMMDD>.xlsx。"""
    return f'{prefix}_{date.today().strftime("%Y%m%d")}.xlsx'
