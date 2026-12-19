"""8D／簡化5D 報表的段落內容（Excel 與 PDF 共用）。

輸入是 CAPAService._to_dict() 的 dict。哪些 D 步驟要印由嚴格度決定（capa_service.rigor_steps），
簡化5D 另外省略空白的選填列，並把負責人、目標結案日移到基本資訊。
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Tuple

from .capa_service import rigor_steps

Row = Tuple[str, str]
SIMPLIFIED = '簡化5D'

# D2 除了問題描述與數量以外的 5W2H 欄位
_D2_EXTRA_FIELDS = [
    ('Where（在哪裡）', 'D2_where'),
    ('When（何時）', 'D2_when'),
    ('Who（誰）', 'D2_who'),
    ('Why（為何是問題）', 'D2_why'),
    ('How（如何發現）', 'D2_how'),
]


# 魚骨圖 6M 的中文標籤（與前端 D4Pane 一致）
_SIX_M_LABELS = {
    'man': '人員（Man）', 'machine': '機器（Machine）', 'material': '材料（Material）',
    'method': '方法（Method）', 'measurement': '量測（Measurement）', 'environment': '環境（Environment）',
}


@dataclass(frozen=True)
class ReportSection:
    title: str      # 中文標題，例如「D3 暫時對策」
    title_en: str   # 英文副標，例如「Containment Action」
    rows: List[Row]


def is_simplified(capa: Dict[str, Any]) -> bool:
    return capa.get('rigor') == SIMPLIFIED


def report_title(capa: Dict[str, Any]) -> str:
    return '簡化 5D 問題解決報告' if is_simplified(capa) else 'AIAG 8D 問題解決報告'


def _v(capa: Dict[str, Any], key: str) -> str:
    value = capa.get(key)
    return '' if value is None else str(value)


def build_meta_rows(capa: Dict[str, Any]) -> List[Row]:
    rows = [
        ('8D 單號', _v(capa, 'no')),
        ('來源類型', 'NCMR' if capa.get('source_type') == 'ncmr' else '客訴'),
        ('嚴重度', _v(capa, 'D0_severity')),
        ('嚴格度', _v(capa, 'rigor')),
        ('狀態', _v(capa, 'status')),
        ('建立日期', _v(capa, 'created_at')[:10]),
        ('結案日期', _v(capa, 'D8_close_date')),
    ]
    if is_simplified(capa):
        # 簡化流程沒有 D0／D1 段落，負責人與期限放在基本資訊
        rows[4:4] = [
            ('負責人', _v(capa, 'D1_leader_name')),
            ('目標結案日', _v(capa, 'D0_deadline')),
        ]
    return rows


def _d0(capa, _simple) -> ReportSection:
    criteria = capa.get('D0_criteria') or []
    return ReportSection('D0 緊急應對', 'Emergency Response', [
        ('症狀描述', _v(capa, 'D0_symptom')),
        ('緊急應對措施', _v(capa, 'D0_emergency_action')),
        ('判斷準則', '、'.join(criteria)),
        ('目標結案日', _v(capa, 'D0_deadline')),
    ])


def _d1(capa, _simple) -> ReportSection:
    return ReportSection('D1 成立團隊', 'Team Formation', [
        ('Champion', _v(capa, 'D1_champion_name')),
        ('Team Leader', _v(capa, 'D1_leader_name')),
    ])


def _d2(capa, simple) -> ReportSection:
    if simple:
        rows = [('問題描述', _v(capa, 'D2_what')), ('數量', _v(capa, 'D2_how_many'))]
        rows += [(label, _v(capa, key)) for label, key in _D2_EXTRA_FIELDS if _v(capa, key)]
        return ReportSection('D2 問題描述', 'Problem Description', rows)
    # What 與 D0 症狀相同或留空時不重複印出
    what, symptom = _v(capa, 'D2_what').strip(), _v(capa, 'D0_symptom').strip()
    if symptom and what in ('', symptom):
        what = '同 D0 症狀描述'
    rows = [('What（是什麼）', what)]
    rows += [(label, _v(capa, key)) for label, key in _D2_EXTRA_FIELDS]
    rows.append(('How Many（數量）', _v(capa, 'D2_how_many')))
    return ReportSection('D2 問題描述 5W2H', 'Problem Description', rows)


def _d3(capa, _simple) -> ReportSection:
    if capa.get('D3_not_required'):
        rows = [('暫時對策', '不需暫時對策')]
        if _v(capa, 'D3_action'):
            rows.append(('說明', _v(capa, 'D3_action')))
        return ReportSection('D3 暫時對策', 'Containment Action', rows)
    rows = [
        ('暫時對策內容', _v(capa, 'D3_action')),
        ('生效日期', _v(capa, 'D3_effective_date')),
    ]
    containment = _containment_text(capa.get('D3_containment') or [])
    if containment:
        rows.append(('圍堵數量', containment))
    rows.append(('有效性驗證', _v(capa, 'D3_verification')))
    return ReportSection('D3 暫時對策', 'Containment Action', rows)


def _qty(value) -> str:
    return '-' if value is None else str(value)


def _containment_text(rows) -> str:
    """圍堵數量逐地點一行，最後一行為已檢／不良合計與不良率。"""
    rows = [r for r in rows if isinstance(r, dict)]
    if not rows:
        return ''
    lines = []
    for r in rows:
        line = (f"{r.get('location', '')}：可疑 {_qty(r.get('suspect_qty'))}"
                f"／已檢 {_qty(r.get('inspected_qty'))}／不良 {_qty(r.get('ng_qty'))}")
        if r.get('disposition'):
            line += f"（{r['disposition']}）"
        lines.append(line)
    inspected = sum(r.get('inspected_qty') or 0 for r in rows)
    ng = sum(r.get('ng_qty') or 0 for r in rows)
    total = f'合計：已檢 {inspected}／不良 {ng}'
    if inspected:
        total += f'（不良率 {ng / inspected * 100:.1f}%）'
    return '\n'.join([*lines, total])


def _analysis_rows(capa) -> List[Row]:
    """5 Why 或魚骨圖中有內容的列。"""
    if (capa.get('D4_tool') or '5why') == '5why':
        return [
            (f'Why {i}', f"{item.get('why', '')} → {item.get('answer', '')}")
            for i, item in enumerate(capa.get('D4_five_why') or [], 1)
            if isinstance(item, dict) and (item.get('why') or item.get('answer'))
        ]
    return [
        (_SIX_M_LABELS.get(key, key), '、'.join(str(x) for x in items if x))
        for key, items in (capa.get('D4_fishbone') or {}).items() if any(items or [])
    ]


def _d4(capa, simple) -> ReportSection:
    analysis = _analysis_rows(capa)
    if simple:
        rows = [('根本原因', _v(capa, 'D4_root_cause'))] + analysis
    else:
        # 完整 8D 分列發生原因（為何做出不良）與流出原因（為何未被攔截）
        rows = [('分析工具', _v(capa, 'D4_tool'))] + analysis + [
            ('發生原因', _v(capa, 'D4_root_cause')),
            ('流出原因', _v(capa, 'D4_escape_cause')),
        ]
    return ReportSection('D4 根本原因分析', 'Root Cause Analysis', rows)


def _d5(capa, simple) -> ReportSection:
    if simple:
        actions = [('永久對策內容', _v(capa, 'D5_action'))]
    else:
        actions = [
            ('永久對策（發生原因）', _v(capa, 'D5_action')),
            ('永久對策（流出原因）', _v(capa, 'D5_escape_action')),
        ]
    return ReportSection('D5 永久對策', 'Permanent Corrective Action', actions + [
        ('預計實施日', _v(capa, 'D5_planned_date')),
        ('驗證計畫', _v(capa, 'D5_verify_plan')),
    ])


def _ica_text(capa) -> str:
    status = capa.get('D6_ica_status')
    if status == '已解除':
        return f"已解除（{_v(capa, 'D6_ica_removed_date') or '未填日期'}）"
    if status == '持續保留':
        return f"持續保留：{_v(capa, 'D6_ica_keep_reason')}"
    return '尚未處置'


def _d6(capa, _simple) -> ReportSection:
    rows = [
        ('實施日期', _v(capa, 'D6_implement_date')),
        ('驗證結果', _v(capa, 'D6_result')),
        ('驗證通過', '是' if capa.get('D6_verified') else '否'),
    ]
    # D3 有暫時對策時，列出其解除或保留情形
    has_interim = not capa.get('D3_not_required') and _v(capa, 'D3_action').strip()
    if has_interim or capa.get('D6_ica_status'):
        rows.append(('暫時對策處置', _ica_text(capa)))
    return ReportSection('D6 實施與驗證', 'Implementation & Verification', rows)


def _d7(capa, _simple) -> ReportSection:
    checked = [a for a in capa.get('D7_actions') or [] if isinstance(a, dict) and a.get('checked')]
    rows = [(a.get('type', ''), a.get('description') or '') for a in checked]
    if not rows:
        rows = [('橫展項目', '無需橫展' if capa.get('D7_not_required') else '（無）')]
    return ReportSection('D7 橫向展開', 'Prevent Recurrence', rows)


def _d8(capa, _simple) -> ReportSection:
    rows = [
        ('效果確認', _v(capa, 'D8_confirmation')),
        ('結案日期', _v(capa, 'D8_close_date')),
    ]
    follow = capa.get('follow_up') or {}
    if follow.get('due'):
        rows.append(('效果追蹤日', str(follow['due'])))
        if follow.get('done_date'):
            rows.append(('追蹤結果', f"{follow.get('verdict') or ''}（{follow['done_date']}）："
                                     f"{follow.get('result') or ''}"))
    return ReportSection('D8 結案確認', 'Closure', rows)


_BUILDERS: Dict[int, Callable[[Dict[str, Any], bool], ReportSection]] = {
    0: _d0, 1: _d1, 2: _d2, 3: _d3, 4: _d4, 5: _d5, 6: _d6, 7: _d7, 8: _d8,
}


def build_d_sections(capa: Dict[str, Any]) -> List[ReportSection]:
    simple = is_simplified(capa)
    return [_BUILDERS[n](capa, simple) for n in rigor_steps(capa.get('rigor'))]
