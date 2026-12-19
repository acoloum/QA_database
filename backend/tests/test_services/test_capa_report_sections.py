"""8D／簡化5D 報表段落：簡化版只印實際步驟，Excel 與 PDF 共用同一份內容。"""
from io import BytesIO

import pytest

from openpyxl import load_workbook

from backend.services.eightd_excel import generate_8d_excel
from backend.services.eightd_pdf import generate_8d_pdf
from backend.services.eightd_sections import build_d_sections, build_meta_rows, report_title


def _capa(**overrides):
    data = {
        'no': 'CAPA-202612-001',
        'source_type': 'ncmr',
        'rigor': '簡化5D',
        'status': '進行中',
        'D0_severity': 'Minor',
        'D0_deadline': '2026-12-31',
        'D1_leader_name': '王小明',
        'D2_what': '外徑超差',
        'D2_where': '進料',
        'D2_how_many': '2 / 10 支',
        'D3_action': '',
        'D3_not_required': True,
        'D4_tool': '5why',
        'D4_five_why': [{'why': '', 'answer': ''}],
        'D4_root_cause': '刀具磨耗',
        'D5_action': '縮短換刀週期',
        'D6_verified': True,
        'D7_actions': [],
        'D8_confirmation': '確認有效',
        'D8_recognition': '表揚',
    }
    data.update(overrides)
    return data


def _titles(capa):
    return [s.title for s in build_d_sections(capa)]


def test_simplified_report_only_prints_simplified_steps():
    capa = _capa()

    assert report_title(capa) == '簡化 5D 問題解決報告'
    assert _titles(capa) == [
        'D2 問題描述', 'D3 暫時對策', 'D4 根本原因分析',
        'D5 永久對策', 'D6 實施與驗證', 'D8 結案確認',
    ]
    meta = dict(build_meta_rows(capa))
    assert meta['負責人'] == '王小明'
    assert meta['目標結案日'] == '2026-12-31'


def test_simplified_sections_skip_empty_optional_rows():
    sections = {s.title: dict(s.rows) for s in build_d_sections(_capa())}

    # D2 只印問題描述、數量與有填的其他 5W2H 欄位
    assert sections['D2 問題描述'] == {
        '問題描述': '外徑超差', '數量': '2 / 10 支', 'Where（在哪裡）': '進料',
    }
    assert sections['D3 暫時對策'] == {'暫時對策': '不需暫時對策'}
    # 5 Why 沒內容就不印分析工具與空白列
    assert sections['D4 根本原因分析'] == {'根本原因': '刀具磨耗'}
    assert '團隊表揚與心得' not in sections['D8 結案確認']


def test_full_8d_report_keeps_all_sections_and_rows():
    capa = _capa(rigor='完整8D', D3_not_required=False, D3_action='全檢隔離')

    assert report_title(capa) == 'AIAG 8D 問題解決報告'
    assert [t.split(' ')[0] for t in _titles(capa)] == [f'D{n}' for n in range(9)]
    sections = {s.title: dict(s.rows) for s in build_d_sections(capa)}
    assert sections['D3 暫時對策']['暫時對策內容'] == '全檢隔離'
    assert 'When（何時）' in sections['D2 問題描述 5W2H']
    assert '團隊表揚與心得' not in sections['D8 結案確認']   # 表揚欄已移除
    assert '負責人' not in dict(build_meta_rows(capa))


def test_simplified_d3_reason_is_printed_when_not_required():
    sections = {s.title: dict(s.rows) for s in build_d_sections(_capa(D3_action='單一批次，已全數報廢'))}

    assert sections['D3 暫時對策'] == {'暫時對策': '不需暫時對策', '說明': '單一批次，已全數報廢'}


def test_excel_and_pdf_render_simplified_report():
    capa = _capa(source_info={'vendor': '測試廠商'})

    ws = load_workbook(generate_8d_excel(capa)).active
    assert ws is not None
    values = [c for row in ws.iter_rows(values_only=True) for c in row if c]
    assert '簡化 5D 問題解決報告' in values
    assert not any(str(v).startswith('D1 ') for v in values)
    assert '王小明' in values

    pdf = generate_8d_pdf(capa)
    assert isinstance(pdf, BytesIO)
    assert pdf.getvalue().startswith(b'%PDF')


def test_full_8d_d7_prints_not_required():
    capa = _capa(rigor='完整8D', D7_actions=[{'type': 'sop', 'checked': False}], D7_not_required=True)
    sections = {s.title: dict(s.rows) for s in build_d_sections(capa)}

    assert sections['D7 橫向展開'] == {'橫展項目': '無需橫展'}


def test_simplified_fishbone_rows_use_chinese_labels_and_skip_empty():
    capa = _capa(D4_tool='fishbone', D4_fishbone={'man': ['訓練不足'], 'machine': [''], 'method': []})
    sections = {s.title: dict(s.rows) for s in build_d_sections(capa)}

    assert sections['D4 根本原因分析'] == {'根本原因': '刀具磨耗', '人員（Man）': '訓練不足'}


def test_full_8d_prints_emergency_action_and_both_causes():
    capa = _capa(
        rigor='完整8D',
        D0_emergency_action='通知客戶並停止出貨',
        D4_escape_cause='首件檢驗未量測外徑',
        D5_escape_action='首件檢驗表加入外徑量測',
    )
    sections = {s.title: dict(s.rows) for s in build_d_sections(capa)}

    assert sections['D0 緊急應對']['緊急應對措施'] == '通知客戶並停止出貨'
    d4 = sections['D4 根本原因分析']
    assert (d4['發生原因'], d4['流出原因']) == ('刀具磨耗', '首件檢驗未量測外徑')
    d5 = sections['D5 永久對策']
    assert d5['永久對策（發生原因）'] == '縮短換刀週期'
    assert d5['永久對策（流出原因）'] == '首件檢驗表加入外徑量測'


def test_simplified_report_keeps_single_cause_and_action():
    sections = {s.title: dict(s.rows) for s in build_d_sections(_capa())}

    assert '流出原因' not in sections['D4 根本原因分析']
    assert sections['D5 永久對策']['永久對策內容'] == '縮短換刀週期'
    assert '永久對策（流出原因）' not in sections['D5 永久對策']


def test_full_8d_report_does_not_repeat_symptom_in_d2_what():
    for what in ('外徑超差', '', None):
        capa = _capa(rigor='完整8D', D0_symptom='外徑超差', D2_what=what)
        d2 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D2')))
        assert d2['What（是什麼）'] == '同 D0 症狀描述'

    capa = _capa(rigor='完整8D', D0_symptom='外徑超差', D2_what='外徑 Ø25.3，規格 Ø25±0.1')
    d2 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D2')))
    assert d2['What（是什麼）'] == '外徑 Ø25.3，規格 Ø25±0.1'


def test_d2_why_label_means_why_it_is_a_problem():
    capa = _capa(rigor='完整8D', D2_why='違反圖面公差')
    d2 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D2')))
    assert d2['Why（為何是問題）'] == '違反圖面公差'


def test_d3_prints_containment_quantities_with_total():
    capa = _capa(rigor='完整8D', D3_not_required=False, D3_action='全檢', D3_containment=[
        {'location': '廠內庫存', 'suspect_qty': 600, 'inspected_qty': 600, 'ng_qty': 60, 'disposition': '隔離重工'},
        {'location': '客戶端', 'suspect_qty': 400, 'inspected_qty': 400, 'ng_qty': 4, 'disposition': ''},
    ])
    d3 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D3')))

    assert d3['圍堵數量'] == (
        '廠內庫存：可疑 600／已檢 600／不良 60（隔離重工）\n'
        '客戶端：可疑 400／已檢 400／不良 4\n'
        '合計：已檢 1000／不良 64（不良率 6.4%）'
    )


def test_d3_without_containment_rows_omits_quantity_row():
    capa = _capa(rigor='完整8D', D3_not_required=False, D3_action='全檢', D3_containment=[])
    d3 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D3')))
    assert '圍堵數量' not in d3


@pytest.mark.parametrize('fields, expected', [
    ({'D6_ica_status': '已解除', 'D6_ica_removed_date': '2026-12-01'}, '已解除（2026-12-01）'),
    ({'D6_ica_status': '持續保留', 'D6_ica_keep_reason': '客戶要求'}, '持續保留：客戶要求'),
    ({}, '尚未處置'),
])
def test_d6_prints_interim_action_disposition(fields, expected):
    capa = _capa(rigor='完整8D', D3_not_required=False, D3_action='全檢', **fields)
    d6 = dict(next(s.rows for s in build_d_sections(capa) if s.title.startswith('D6')))
    assert d6['暫時對策處置'] == expected


def test_d6_omits_disposition_when_no_interim_action():
    d6 = dict(next(s.rows for s in build_d_sections(_capa()) if s.title.startswith('D6')))
    assert '暫時對策處置' not in d6
