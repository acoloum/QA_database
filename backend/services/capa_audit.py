"""CAPA 步驟異動稽核：儲存前後比對有變動的欄位，並把稽核紀錄整理成可閱讀的異動歷程。"""
from copy import deepcopy
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import joinedload

from ..models import AuditLog, CorrectiveAction, Inspector

# API 欄位鍵 → (模型屬性, 顯示名稱)；鍵與 CAPAService._to_dict 一致
STEP_AUDIT_FIELDS: Dict[str, Tuple[str, str]] = {
    'status':              ('status',              '狀態'),
    'rigor':               ('rigor',               '嚴格度'),
    'D0_symptom':          ('d0_symptom',          'D0 症狀描述'),
    'D0_emergency_action': ('d0_emergency_action', 'D0 緊急應對措施'),
    'D0_criteria':         ('d0_criteria',         'D0 判斷準則'),
    'D0_severity':         ('d0_severity',         '嚴重度'),
    'D0_deadline':         ('d0_deadline',         '目標結案日'),
    'D1_champion_id':      ('d1_champion_id',      'D1 倡導者'),
    'D1_leader_id':        ('d1_leader_id',        '負責人'),
    'D1_members':          ('d1_members',          'D1 團隊成員'),
    'D2_what':             ('d2_what',             'D2 What'),
    'D2_where':            ('d2_where',            'D2 Where'),
    'D2_when':             ('d2_when',             'D2 When'),
    'D2_who':              ('d2_who',              'D2 Who'),
    'D2_why':              ('d2_why',              'D2 Why'),
    'D2_how':              ('d2_how',              'D2 How'),
    'D2_how_many':         ('d2_how_many',         'D2 How Many'),
    'D3_action':           ('d3_action',           'D3 暫時對策'),
    'D3_effective_date':   ('d3_effective_date',   'D3 生效日期'),
    'D3_verification':     ('d3_verification',     'D3 有效性驗證'),
    'D3_not_required':     ('d3_not_required',     'D3 無需暫時對策'),
    'D3_containment':      ('d3_containment',      'D3 圍堵數量'),
    'D4_tool':             ('d4_tool',             'D4 分析工具'),
    'D4_five_why':         ('d4_five_why',         'D4 5 Why'),
    'D4_fishbone':         ('d4_fishbone',         'D4 魚骨圖'),
    'D4_root_cause':       ('d4_root_cause',       'D4 根本原因／發生原因'),
    'D4_escape_cause':     ('d4_escape_cause',     'D4 流出原因'),
    'D5_action':           ('d5_action',           'D5 永久對策'),
    'D5_escape_action':    ('d5_escape_action',    'D5 流出對策'),
    'D5_planned_date':     ('d5_planned_date',     'D5 預計完成日'),
    'D5_verify_plan':      ('d5_verify_plan',      'D5 驗證計畫'),
    'D6_implement_date':   ('d6_implement_date',   'D6 實施日期'),
    'D6_result':           ('d6_result',           'D6 驗證結果'),
    'D6_verified':         ('d6_verified',         'D6 驗證通過'),
    'D6_ica_status':       ('d6_ica_status',       'D6 暫時對策處置'),
    'D6_ica_removed_date': ('d6_ica_removed_date', 'D6 暫時對策解除日'),
    'D6_ica_keep_reason':  ('d6_ica_keep_reason',  'D6 暫時對策保留原因'),
    'D7_actions':          ('d7_actions',          'D7 橫展項目'),
    'D7_not_required':     ('d7_not_required',     'D7 無需橫展'),
    'D8_confirmation':     ('d8_confirmation',     'D8 效果確認'),
}

ACTION_LABELS = {
    'create': '建立', 'update': '修改', 'close': '結案', 'reopen': '重新開啟', 'delete': '刪除',
    'follow_up': '效果追蹤',
}

# 單次查詢的歷程筆數上限（清單需有界）
HISTORY_LIMIT = 200

# 與前端 capaD7Types.ts 一致
_D7_TYPE_LABELS = {
    'pfmea': 'PFMEA 更新', 'control_plan': '管制計畫更新', 'sop': 'SOP / WI 更新',
    'training': '教育訓練', 'cross_part': '跨料號水平展開', 'customer_notify': '客戶通知', 'other': '其他',
}


def step_snapshot(ca: CorrectiveAction) -> Dict[str, Any]:
    """儲存前的欄位快照；JSON 欄位深拷貝，避免就地修改時前後值相同。"""
    return {key: deepcopy(getattr(ca, attr)) for key, (attr, _label) in STEP_AUDIT_FIELDS.items()}


def changed_fields(
    before: Dict[str, Any], ca: CorrectiveAction,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """回傳 (改前, 改後) 只含有變動的欄位；空字串與 NULL 視為相同。"""
    old, new = {}, {}
    for key, (attr, _label) in STEP_AUDIT_FIELDS.items():
        after = getattr(ca, attr)
        if _normalize(before.get(key)) != _normalize(after):
            old[key] = before.get(key)
            new[key] = deepcopy(after)
    return old, new


def _normalize(value: Any) -> Any:
    return None if value in ('', [], {}) else value


# ── 異動歷程 ─────────────────────────────────────────────────

def capa_history(capa_id: int) -> List[Dict[str, Any]]:
    """此 CAPA 的稽核紀錄（新到舊），欄位值轉成可閱讀文字。"""
    logs = (
        AuditLog.query
        .options(joinedload(AuditLog.user))
        .filter_by(module='CAPA', record_id=capa_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    names = _inspector_names(logs)
    return [_history_entry(log, names) for log in logs]


def _history_entry(log: AuditLog, names: Dict[int, str]) -> Dict[str, Any]:
    old = log.old_value or {}
    new = log.new_value or {}
    entry: Dict[str, Any] = {
        'id': log.id,
        'at': log.created_at.isoformat() if log.created_at else None,
        'user': log.user.username if log.user else None,
        'action': log.action,
        'action_label': ACTION_LABELS.get(log.action, log.action),
        'step': _step_label(new.get('step')),
        'changes': [],
        'note': None,
    }
    if log.action == 'update':
        old_fields = old.get('fields') or {}
        new_fields = new.get('fields') or {}
        entry['changes'] = [
            {
                'field': key,
                'label': STEP_AUDIT_FIELDS.get(key, (None, key))[1],
                'old': _display(key, old_fields.get(key), names),
                'new': _display(key, new_fields.get(key), names),
            }
            for key in new_fields
        ]
    elif log.action == 'reopen':
        entry['note'] = new.get('reason')
    elif log.action == 'close':
        entry['note'] = old.get('d8_confirmation') or None
        if new.get('follow_up_due'):
            entry['note'] = f"效果追蹤日：{new['follow_up_due']}"
    elif log.action == 'follow_up':
        entry['note'] = f"{new.get('verdict', '')}：{new.get('result', '')}"
    return entry


def _step_label(step: Any) -> Any:
    """儲存時帶的步驟代號轉成中文名稱，例如 D4 → 「D4 根本原因」、basics → 「基本資訊」。"""
    from .capa_service import D_STEP_LABELS   # capa_service 引用本模組，延後載入

    if step == 'basics':
        return '基本資訊'
    if isinstance(step, str) and step[:1] == 'D' and step[1:].isdigit():
        return D_STEP_LABELS.get(int(step[1:]), step)
    return step


def _inspector_names(logs: List[AuditLog]) -> Dict[int, str]:
    """一次查出歷程中出現的人員 ID 名稱。"""
    ids = set()
    for log in logs:
        for side in (log.old_value or {}, log.new_value or {}):
            fields = side.get('fields') or {}
            for key in ('D1_champion_id', 'D1_leader_id'):
                if isinstance(fields.get(key), int):
                    ids.add(fields[key])
            ids.update(m for m in fields.get('D1_members') or [] if isinstance(m, int))
    if not ids:
        return {}
    return {i.id: i.name for i in Inspector.query.filter(Inspector.id.in_(ids)).all()}


def _display(key: str, value: Any, names: Dict[int, str]) -> str:
    """把欄位值轉成畫面顯示文字；空值回傳空字串。"""
    # 報表模組會反向引用 capa_service（其又引用本模組），延後載入以免循環 import
    from .eightd_sections import _SIX_M_LABELS, _containment_text

    if value is None or value == '' or value == [] or value == {}:
        return ''
    if isinstance(value, bool):
        return '是' if value else '否'
    if key in ('D1_champion_id', 'D1_leader_id'):
        return names.get(value, f'#{value}')
    if key == 'D1_members':
        return '、'.join(names.get(m, f'#{m}') for m in value)
    if key == 'D0_criteria' and isinstance(value, list):
        return '、'.join(str(v) for v in value)
    if key == 'D3_containment' and isinstance(value, list):
        return _containment_text(value)
    if key == 'D4_five_why' and isinstance(value, list):
        return '\n'.join(
            f"Why {i}：{w.get('why', '')} → {w.get('answer', '')}"
            for i, w in enumerate(value, 1)
            if isinstance(w, dict) and (w.get('why') or w.get('answer'))
        )
    if key == 'D4_fishbone' and isinstance(value, dict):
        return '\n'.join(
            f"{_SIX_M_LABELS.get(k, k)}：{'、'.join(str(x) for x in items if x)}"
            for k, items in value.items() if any(items or [])
        )
    if key == 'D7_actions' and isinstance(value, list):
        checked = [a for a in value if isinstance(a, dict) and a.get('checked')]
        return '、'.join(_D7_TYPE_LABELS.get(str(a.get('type')), str(a.get('type'))) for a in checked)
    return str(value)
