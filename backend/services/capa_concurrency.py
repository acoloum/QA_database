"""CAPA 多人同時編輯保護。

每個分頁（與簡化流程的基本資訊列）依其欄位內容算出「內容指紋」，隨明細一起回傳。
前端儲存時帶回載入當下的指紋；若該分頁在這段期間已被他人改過（指紋不同），
拒絕儲存並告知最後修改者，避免後存的人在不知情下蓋掉別人的內容。
只比對同一分頁的欄位，不同人編輯不同分頁不會互相阻擋；不需額外的資料庫欄位。
"""
import hashlib
import json
from datetime import timezone
from typing import Any, Dict, Optional

from ..errors import ConflictError
from ..models import AuditLog

# 各分頁儲存時送出的欄位（與前端 useCapaDraft.sectionPayload 一致）
SECTION_FIELDS: Dict[str, tuple] = {
    'basics': ('D0_severity', 'rigor', 'D0_deadline', 'D1_leader_id'),
    'D0': ('D0_symptom', 'D0_criteria', 'D0_severity', 'D0_deadline', 'D0_emergency_action', 'rigor'),
    'D1': ('D1_champion_id', 'D1_leader_id', 'D1_members'),
    'D2': ('D2_what', 'D2_where', 'D2_when', 'D2_who', 'D2_why', 'D2_how', 'D2_how_many'),
    'D3': ('D3_action', 'D3_effective_date', 'D3_verification', 'D3_not_required', 'D3_containment'),
    'D4': ('D4_tool', 'D4_five_why', 'D4_fishbone', 'D4_root_cause', 'D4_escape_cause'),
    'D5': ('D5_action', 'D5_escape_action', 'D5_planned_date', 'D5_verify_plan'),
    'D6': ('D6_implement_date', 'D6_result', 'D6_verified',
           'D6_ica_status', 'D6_ica_removed_date', 'D6_ica_keep_reason'),
    'D7': ('D7_actions', 'D7_not_required'),
}


def _fingerprint(values: Dict[str, Any], fields: tuple) -> str:
    payload = json.dumps(
        {f: values.get(f) for f in fields},
        sort_keys=True, ensure_ascii=False, default=str, separators=(',', ':'),
    )
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]


def section_versions(values: Dict[str, Any]) -> Dict[str, str]:
    """依明細欄位值（API 格式）算出各分頁的內容指紋。"""
    return {section: _fingerprint(values, fields) for section, fields in SECTION_FIELDS.items()}


def _last_editor(capa_id: int) -> Optional[Dict[str, Optional[str]]]:
    """此 CAPA 最近一筆稽核紀錄的操作者與時間（本機時區）。"""
    log = (
        AuditLog.query
        .filter_by(module='CAPA', record_id=capa_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .first()
    )
    if not log:
        return None
    at = log.created_at
    if at is not None and at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return {
        'user': log.user.username if log.user else None,
        'at': at.astimezone().strftime('%m/%d %H:%M') if at else None,
    }


def section_conflict(capa_id: int, section: str, label: str, current_version: str) -> ConflictError:
    """分頁已被他人修改時回傳的 409 錯誤；details 帶最新指紋，前端據以重新載入後再儲存。"""
    editor = _last_editor(capa_id)
    who = '其他人'
    if editor and editor['user']:
        who = editor['user'] + (f'（{editor["at"]}）' if editor['at'] else '')
    return ConflictError(
        f'「{label}」已被{who}修改，畫面已載入最新內容並保留你尚未儲存的修改，請確認後再儲存',
        details={
            'section': section,
            'current_version': current_version,
            'last_editor': editor['user'] if editor else None,
            'last_edited_at': editor['at'] if editor else None,
        },
    )
