"""CAPA 服務 — D0-D8 完整 8D 流程、gate 機制、D7 任務產生、AIAG 報表"""
from datetime import datetime, date, timedelta, timezone
from io import BytesIO
from typing import List, Optional, Dict, Any
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload
from ..extensions import db
from ..errors import APIError, NotFoundError
from ..models import AuditLog, CorrectiveAction, NCMR, CustomerComplaint, Inspector, ActionTask
from ..utils import generate_number, ilike_contains
from .task_service import TaskService
from .audit_service import AuditService
from .capa_audit import changed_fields, step_snapshot
from .capa_concurrency import SECTION_FIELDS, section_conflict, section_versions
from .list_export import build_list_workbook, ensure_export_size

# 嚴重度 → 嚴格度預設映射（可 override）
SEVERITY_RIGOR_MAP = {
    'Critical': '完整8D',
    'Major':    '完整8D',
    'Minor':    '簡化5D',
}

# 嚴重度 → 目標結案天數（自開立日起算；前端 capaDeadline.ts 需保持一致）
SEVERITY_TARGET_DAYS = {
    'Critical': 14,
    'Major':    30,
    'Minor':    45,
}

VALID_SOURCE_TYPES = {'ncmr', 'complaint'}

# 各嚴格度要走的 D 步驟（前端 hooks/useCapa.ts 的 RIGOR_STEPS 需保持一致）
# 簡化5D：問題描述 → 暫時對策 → 根本原因 → 永久對策 → 實施驗證 → 結案
RIGOR_STEPS = {
    '完整8D': [0, 1, 2, 3, 4, 5, 6, 7, 8],
    '簡化5D': [2, 3, 4, 5, 6, 8],
}


STEP_KEYS = {f'D{n}' for n in range(9)}
# D6 暫時對策處置
ICA_STATUSES = ('已解除', '持續保留')
MAX_CONTAINMENT_ROWS = 20
# 重新開啟原因上限
REOPEN_REASON_MAX = 500
# 刪除原因上限
DELETE_REASON_MAX = 500
# 橫展任務狀態的中文名稱（錯誤訊息用）
TASK_STATUS_LABELS = {
    'pending': '未開始',
    'in_progress': '進行中',
    'completed': '已完成',
    'waived': '已豁免',
}

# 結案後效果追蹤：預設結案後 90 天（選填），到期前 FOLLOW_UP_REMIND_DAYS 天起列入提醒
FOLLOW_UP_DEFAULT_DAYS = 90
FOLLOW_UP_REMIND_DAYS = 7
FOLLOW_UP_MAX_DAYS = 730
FOLLOW_UP_VERDICTS = ('有效', '再發生')
FOLLOW_UP_RESULT_MAX = 1000
# 清單關鍵字長度上限
KEYWORD_MAX = 100


def rigor_steps(rigor: Optional[str]) -> List[int]:
    """取得嚴格度對應的步驟；未知或空值視為完整8D（與模型預設一致）。"""
    return RIGOR_STEPS.get(rigor or '完整8D', RIGOR_STEPS['完整8D'])

# 各 D 步驟顯示名稱（結案檢查訊息用）
D_STEP_LABELS = {
    0: 'D0 緊急應對', 1: 'D1 成立團隊', 2: 'D2 問題描述',
    3: 'D3 暫時對策', 4: 'D4 根本原因', 5: 'D5 永久對策',
    6: 'D6 實施驗證', 7: 'D7 橫向展開', 8: 'D8 結案確認',
}

# D8 效果確認範本（與前端 capaEffectiveness.ts 一致）
EFFECTIVENESS_TEMPLATE = '追蹤期間／批數：\n追蹤結果：\n是否再發生：'


def effectiveness_filled(text: Optional[str]) -> bool:
    """效果確認是否有實質內容：只帶入範本標題（每行冒號後皆空白）視為未填。"""
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    if not lines:
        return False
    return any(not (line.endswith('：') or line.endswith(':')) for line in lines)


# D7 橫展類型對應任務 category
D7_TYPE_CATEGORY = {
    'pfmea':           'pfmea',
    'control_plan':    'control_plan',
    'sop':             'sop',
    'training':        'training',
    'cross_part':      'cross_part',
    'customer_notify': 'customer_notify',
    'other':           'other',
}


class CAPAService:

    # ── 序號產生 ─────────────────────────────────────────────
    @staticmethod
    def _gen_8d_number() -> str:
        return generate_number('CAPA', '異常矯正單', '8D單號')

    # ── 從源頭建立 CAPA ──────────────────────────────────────
    @staticmethod
    def _create_from_source(
        source_type: str,
        source_id: int,
        symptom: Optional[str] = None,
        severity: str = 'Major',
        creator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """從 NCMR 或客訴開立新 CAPA"""
        if source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f'CAPA 來源類型無效：{source_type}，必須為 ncmr 或 complaint')

        # 驗證來源存在
        d2_what = d2_who = d2_where = d2_how = d2_how_many = None
        if source_type == 'ncmr':
            source = NCMR.active_query().filter_by(id=source_id).first()
            if not source:
                raise ValueError(f'NCMR #{source_id} 不存在')
            symptom = symptom or source.description
            # 從 NCMR 預填 D2 5W2H
            d2_what     = source.description
            d2_who      = source.vendor
            d2_where    = source.source
            d2_how      = source.defect_detail
            qty_str     = f"{source.defect_quantity or '?'} / {source.quantity or '?'} 支"
            d2_how_many = qty_str
        else:
            source = CustomerComplaint.active_query().filter_by(id=source_id).first()
            if not source:
                raise ValueError(f'客訴 #{source_id} 不存在')
            symptom = symptom or source.description
            d2_what = source.description

        # 預設嚴格度
        rigor = SEVERITY_RIGOR_MAP.get(severity, '完整8D')
        # 有 D0 分頁的流程，來源描述只帶入 D0 症狀；D2 What 留給使用者細化，避免同一段文字填兩次
        if 0 in rigor_steps(rigor):
            d2_what = None

        ca = CorrectiveAction(
            eight_d_number = CAPAService._gen_8d_number(),
            source_type    = source_type,
            source_id      = source_id,
            ncmr_id        = source_id if source_type == 'ncmr' else None,
            status         = '進行中',
            rigor          = rigor,
            confirmed_steps = [],   # 預填的 D0／D2 需使用者儲存後才算完成
            d0_symptom     = symptom,
            d0_severity    = severity,
            d0_deadline    = target_deadline(date.today(), severity),
            # D2 從來源預填
            d2_what        = d2_what,
            d2_who         = d2_who,
            d2_where       = d2_where,
            d2_how         = d2_how,
            d2_how_many    = d2_how_many,
        )
        db.session.add(ca)
        db.session.flush()

        # 更新 NCMR 狀態
        if source_type == 'ncmr' and hasattr(source, 'status'):
            source.status = '矯正中'

        return CAPAService._to_dict(ca)

    @staticmethod
    def create_from_source(
        source_type: str,
        source_id: int,
        symptom: Optional[str] = None,
        severity: str = 'Major',
        creator_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """相容既有客訴流程；來源 route 的全面交易遷移由 Task 8 完成。"""
        try:
            result = CAPAService._create_from_source(
                source_type,
                source_id,
                symptom,
                severity,
                creator_id,
            )
            db.session.commit()
            return result
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def open_from_ncmr(
        ncmr_id: int,
        *,
        symptom: Optional[str] = None,
        severity: str = 'Major',
        actor_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """在單一交易內開立 CAPA、更新 NCMR 並寫入一筆稽核。"""
        try:
            statement = (
                db.select(NCMR)
                .where(NCMR.id == ncmr_id, NCMR.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            ncmr = db.session.execute(statement).scalar_one_or_none()
            if not ncmr:
                raise NotFoundError(f'NCMR #{ncmr_id} 不存在')
            if ncmr.related_capa_id:
                raise APIError(
                    '此 NCMR 已開立 CAPA，不可重複開立',
                    code='CONFLICT',
                    status_code=409,
                )

            old_source = {
                'status': ncmr.status,
                'related_capa_id': ncmr.related_capa_id,
                'related_capa_source': ncmr.related_capa_source,
            }
            result = CAPAService._create_from_source(
                'ncmr',
                ncmr_id,
                symptom or ncmr.description,
                severity,
                actor_id,
            )
            ncmr.related_capa_id = result['id']
            ncmr.related_capa_source = 'capa'
            AuditService.record(
                actor_id=actor_id,
                action='create',
                module='CAPA',
                record_id=result['id'],
                old_value={'source': old_source},
                new_value={
                    'eight_d_number': result.get('no'),
                    'source_type': 'ncmr',
                    'source_id': ncmr_id,
                    'source': {
                        'status': ncmr.status,
                        'related_capa_id': ncmr.related_capa_id,
                        'related_capa_source': ncmr.related_capa_source,
                    },
                },
            )
            db.session.commit()
            return result
        except Exception:
            db.session.rollback()
            raise

    # ── 查詢列表 ─────────────────────────────────────────────
    @staticmethod
    def list_capas(
        page: int = 1,
        per_page: int = 20,
        **filters: Any,
    ) -> Dict[str, Any]:
        """篩選條件同 _filtered_list_query。"""
        q = CAPAService._filtered_list_query(**filters)
        total = q.count()
        items = q.options(
                      joinedload(CorrectiveAction.leader),
                      joinedload(CorrectiveAction.owner),
                  )\
                  .order_by(CorrectiveAction.id.desc())\
                  .offset((page - 1) * per_page).limit(per_page).all()
        return {
            'data':     CAPAService._to_list_dicts(items),
            'total':    total,
            'page':     page,
            'per_page': per_page,
        }

    @staticmethod
    def _filtered_list_query(
        source_type: Optional[str] = None,
        status: Optional[str] = None,
        date_from: Optional[date | str] = None,
        date_to: Optional[date | str] = None,
        keyword: Optional[str] = None,
        rigor: Optional[str] = None,
        severity: Optional[str] = None,
        overdue: bool = False,
        leader_id: Optional[int] = None,
    ):
        """列表與匯出共用的篩選查詢，兩者的結果集必須一致。

        keyword 模糊比對 8D單號、負責人，以及來源 NCMR／客訴的單號、廠商／客戶、不良描述
        （pg_trgm 索引見 migration 54、66）。overdue 只看進行中且已過目標結案日者。
        leader_id 比對負責人（D1 Leader；舊單據未指定時以負責人員欄位為準，與列表顯示一致）。"""
        q = CorrectiveAction.active_query().filter(
            CorrectiveAction.eight_d_number.isnot(None)
        )
        if source_type:
            q = q.filter_by(source_type=source_type)
        if status:
            q = q.filter_by(status=status)
        if rigor:
            if rigor not in RIGOR_STEPS:
                raise ValueError(f'嚴格度無效：{rigor}')
            q = q.filter_by(rigor=rigor)
        if severity:
            if severity not in SEVERITY_RIGOR_MAP:
                raise ValueError(f'嚴重度無效：{severity}')
            q = q.filter_by(d0_severity=severity)
        if leader_id is not None:
            q = q.filter(or_(
                CorrectiveAction.d1_leader_id == leader_id,
                and_(CorrectiveAction.d1_leader_id.is_(None), CorrectiveAction.owner_id == leader_id),
            ))
        if overdue:
            q = q.filter(
                CorrectiveAction.status == '進行中',
                CorrectiveAction.d0_deadline < date.today(),
            )
        keyword = (keyword or '').strip()
        if keyword:
            if len(keyword) > KEYWORD_MAX:
                raise ValueError(f'關鍵字不可超過 {KEYWORD_MAX} 字')
            q = q.filter(CAPAService._keyword_condition(keyword))
        if date_from:
            q = q.filter(CorrectiveAction.created_at >= datetime.combine(_coerce_date(date_from), datetime.min.time()))
        if date_to:
            q = q.filter(CorrectiveAction.created_at <= datetime.combine(_coerce_date(date_to), datetime.max.time()))
        return q

    @staticmethod
    def _keyword_condition(keyword: str):
        """關鍵字比對：CAPA 本身欄位，或其來源單／負責人符合者。"""
        ncmr_ids = db.select(NCMR.id).where(or_(
            ilike_contains(NCMR.ncmr_number, keyword),
            ilike_contains(NCMR.vendor, keyword),
            ilike_contains(NCMR.description, keyword),
        ))
        complaint_ids = db.select(CustomerComplaint.id).where(or_(
            ilike_contains(CustomerComplaint.complaint_no, keyword),
            ilike_contains(CustomerComplaint.customer, keyword),
            ilike_contains(CustomerComplaint.description, keyword),
        ))
        inspector_ids = db.select(Inspector.id).where(ilike_contains(Inspector.name, keyword))
        return or_(
            ilike_contains(CorrectiveAction.eight_d_number, keyword),
            CorrectiveAction.ncmr_id.in_(ncmr_ids),
            and_(CorrectiveAction.source_type == 'ncmr', CorrectiveAction.source_id.in_(ncmr_ids)),
            and_(CorrectiveAction.source_type == 'complaint', CorrectiveAction.source_id.in_(complaint_ids)),
            CorrectiveAction.d1_leader_id.in_(inspector_ids),
            CorrectiveAction.owner_id.in_(inspector_ids),
        )

    # ── 匯出 ─────────────────────────────────────────────────
    _EXPORT_COLUMNS = (
        ('8D單號', 20), ('來源類型', 9), ('來源單號', 20), ('廠商／客戶', 18),
        ('材質', 12), ('規格', 20), ('不良描述', 40), ('嚴重度', 9), ('嚴格度', 10),
        ('狀態', 9), ('進度(%)', 9), ('負責人', 12), ('建立日期', 17),
        ('目標結案日', 14), ('D3 暫時對策', 30), ('D4 根本原因', 30),
        ('D5 永久對策', 30), ('D6 驗證通過', 11), ('D8 結案日期', 12),
        ('效果追蹤日', 12), ('追蹤判定', 9),
    )

    _SOURCE_TYPE_LABELS = {'ncmr': 'NCMR', 'complaint': '客訴'}

    @staticmethod
    def export_list(**filters: Any) -> BytesIO:
        """依列表篩選條件匯出全部符合的 CAPA（不分頁，受 EXPORT_MAX_ROWS 限制）。"""
        q = CAPAService._filtered_list_query(**filters)
        ensure_export_size(q.count())
        items = q.options(
            joinedload(CorrectiveAction.leader),
            joinedload(CorrectiveAction.owner),
        ).order_by(CorrectiveAction.id.desc()).all()
        ncmr_map, complaint_map = CAPAService._load_list_sources(items)

        def row(ca: CorrectiveAction) -> list:
            source_no = vendor = material = spec = description = None
            kind, source_id = CAPAService._list_source_key(ca)
            if kind == 'ncmr' and source_id in ncmr_map:
                n = ncmr_map[source_id]
                source_no, vendor, material, spec, description = (
                    n.ncmr_number, n.vendor, n.material, n.product_info, n.description)
            elif kind == 'complaint' and source_id in complaint_map:
                c = complaint_map[source_id]
                source_no, vendor, material, spec, description = (
                    c.complaint_no, c.customer, c.material, c.spec, c.description)
            return [
                ca.eight_d_number,
                CAPAService._SOURCE_TYPE_LABELS.get(kind or '', ca.source_type),
                source_no, vendor, material, spec, description,
                ca.d0_severity, ca.rigor, ca.status,
                CAPAService._calc_progress(ca)['percent'],
                ca.leader.name if ca.leader else (ca.owner.name if ca.owner else None),
                ca.created_at, ca.d0_deadline,
                ca.d3_action, ca.d4_root_cause, ca.d5_action,
                bool(ca.d6_verified), ca.d8_close_date,
                ca.follow_up_due, ca.follow_up_verdict,
            ]

        return build_list_workbook(
            '矯正措施清單', CAPAService._EXPORT_COLUMNS, (row(ca) for ca in items),
        )

    # ── 取得明細 ─────────────────────────────────────────────
    @staticmethod
    def get_detail(capa_id: int) -> Optional[Dict[str, Any]]:
        ca = CorrectiveAction.active_query().filter_by(id=capa_id).first()
        return CAPAService._to_dict(ca) if ca else None

    # ── 更新各 D 步驟 ────────────────────────────────────────
    @staticmethod
    def update_step(
        capa_id: int, data: Dict[str, Any], *, actor_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """更新任意 D 步驟欄位（不觸發 gate，gate 由 close 路由處理）。
        有欄位變動時寫入稽核紀錄（只記變動欄位的改前／改後）。

        帶 base_version（該分頁載入時的內容指紋）時，若此分頁已被他人修改則拒絕儲存（409）。"""
        # 鎖住此列，讓「比對指紋 → 寫入」之間不會被其他儲存插隊
        ca = db.session.execute(
            db.select(CorrectiveAction)
            .where(CorrectiveAction.id == capa_id, CorrectiveAction.deleted_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if not ca:
            raise ValueError('CAPA 不存在')
        if ca.status == '已結案':
            raise ValueError('已結案的 CAPA 不可修改')
        before = step_snapshot(ca)

        # 狀態只能經由結案（close）與重新開啟（reopen）變更；
        # 步驟儲存若可改狀態，會跳過結案 gate、不寫結案日與稽核、也不連動來源單
        if 'status' in data or '狀態' in data:
            raise ValueError('步驟儲存不可變更狀態，請使用結案或重新開啟')
        # 先檢查格式與人員是否存在，再套用任何欄位（不合法時資料完全不動）
        data = _clean_step_payload(data)

        # 記錄使用者實際儲存過的步驟（前端各分頁儲存時會帶 step）
        step = data.get('step')

        # 多人同時編輯：此分頁內容與載入時不同，表示已被他人修改
        base_version = data.pop('base_version', None)
        if base_version is not None:
            if not isinstance(base_version, str):
                raise ValueError('base_version 格式錯誤')
            if isinstance(step, str) and step in SECTION_FIELDS:
                current = section_versions(step_field_values(ca))[step]
                if base_version != current:
                    label = D_STEP_LABELS.get(int(step[1:])) if step.startswith('D') else '基本資訊'
                    raise section_conflict(ca.id, step, label or step, current)
        if step in STEP_KEYS and ca.confirmed_steps is not None and step not in ca.confirmed_steps:
            ca.confirmed_steps = [*ca.confirmed_steps, step]   # 指派新 list，JSON 變更才會被偵測

        # D0
        _setif(ca, 'd0_symptom',   data, 'D0_symptom')
        _setif(ca, 'd0_criteria',  data, 'D0_criteria')
        _setif(ca, 'd0_deadline',  data, 'D0_deadline',  _parse_date)
        _setif(ca, 'd0_emergency_action', data, 'D0_emergency_action')
        if 'D0_severity' in data:
            old_severity = ca.d0_severity
            ca.d0_severity = data['D0_severity']
            # 目標結案日仍是舊嚴重度自動帶入的值（或空白）時，跟著新嚴重度重算；手動改過的不動
            if 'D0_deadline' not in data and old_severity != ca.d0_severity:
                opened = _opened_date(ca)
                if ca.d0_deadline is None or ca.d0_deadline == target_deadline(opened, old_severity):
                    ca.d0_deadline = target_deadline(opened, ca.d0_severity)
            # 聯動嚴格度（若 rigor 未被明確 override）
            if 'rigor' not in data:
                ca.rigor = SEVERITY_RIGOR_MAP.get(data['D0_severity'], ca.rigor)
        if 'rigor' in data:
            if data['rigor'] not in RIGOR_STEPS:
                raise ValueError(f"嚴格度無效：{data['rigor']}")
            ca.rigor = data['rigor']   # 明確 override

        # D1
        _setif(ca, 'd1_champion_id', data, 'D1_champion_id')
        _setif(ca, 'd1_leader_id',   data, 'D1_leader_id')
        _setif(ca, 'd1_members',     data, 'D1_members')

        # D2 5W2H
        for fld in ('what', 'where', 'when', 'who', 'why', 'how', 'how_many'):
            _setif(ca, f'd2_{fld}', data, f'D2_{fld}')

        # D3
        _setif(ca, 'd3_action',        data, 'D3_action')
        _setif(ca, 'd3_effective_date', data, 'D3_effective_date', _parse_date)
        _setif(ca, 'd3_verification',   data, 'D3_verification')
        if 'D3_not_required' in data:
            ca.d3_not_required = bool(data['D3_not_required'])
        if 'D3_containment' in data:
            ca.d3_containment = _clean_containment(data['D3_containment'])

        # D4
        _setif(ca, 'd4_tool',       data, 'D4_tool')
        _setif(ca, 'd4_five_why',   data, 'D4_five_why')
        _setif(ca, 'd4_fishbone',   data, 'D4_fishbone')
        _setif(ca, 'd4_root_cause', data, 'D4_root_cause')
        _setif(ca, 'd4_escape_cause', data, 'D4_escape_cause')

        # D5
        _setif(ca, 'd5_action',       data, 'D5_action')
        _setif(ca, 'd5_escape_action', data, 'D5_escape_action')
        _setif(ca, 'd5_planned_date', data, 'D5_planned_date', _parse_date)
        _setif(ca, 'd5_verify_plan',  data, 'D5_verify_plan')

        # D6 verified gate
        if 'D6_verified' in data:
            ca.d6_verified = bool(data['D6_verified'])
        _setif(ca, 'd6_implement_date', data, 'D6_implement_date', _parse_date)
        _setif(ca, 'd6_result',         data, 'D6_result')
        if 'D6_ica_status' in data:
            status = data['D6_ica_status'] or None
            if status is not None and status not in ICA_STATUSES:
                raise ValueError(f'暫時對策處置無效：{status}')
            ca.d6_ica_status = status
        _setif(ca, 'd6_ica_removed_date', data, 'D6_ica_removed_date', _parse_date)
        _setif(ca, 'd6_ica_keep_reason',  data, 'D6_ica_keep_reason')
        # 只在這次有動到 D6 時檢查，避免舊單據儲存其他步驟時被擋
        if ca.d6_verified and any(k.startswith('D6_') for k in data):
            missing = _d6_verification_missing(ca)
            if missing:
                db.session.rollback()   # 本次已套用的欄位一併放棄
                raise ValueError(f'勾選「驗證通過」前請先填寫{"、".join(missing)}')

        try:
            # D7：「無需橫展」與勾選項目互斥，先檢查再同步任務
            if 'D7_not_required' in data:
                ca.d7_not_required = bool(data['D7_not_required'])
            d7_actions = data['D7_actions'] if 'D7_actions' in data else (ca.d7_actions or [])
            if ca.d7_not_required and _any_d7_checked(d7_actions):
                raise ValueError('已勾選橫展項目時不可同時選擇「無需橫展」')

            # D7 橫展（同步處理任務）
            if 'D7_actions' in data:
                CAPAService._sync_d7_tasks(ca, data['D7_actions'])

            # D8
            _setif(ca, 'd8_confirmation', data, 'D8_confirmation')

            old_fields, new_fields = changed_fields(before, ca)
            if new_fields:
                AuditService.record(
                    actor_id=actor_id,
                    action='update',
                    module='CAPA',
                    record_id=ca.id,
                    old_value={'step': step, 'fields': old_fields},
                    new_value={'step': step, 'fields': new_fields},
                )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        return CAPAService._to_dict(ca)

    # ── D7 任務同步 ──────────────────────────────────────────
    @staticmethod
    def _sync_d7_tasks(ca: CorrectiveAction, actions: List[Dict]) -> None:
        """依 D7_actions 清單新增/刪除橫展任務"""
        existing = {
            t.category: t
            for t in ActionTask.query.filter_by(source_type='capa', source_id=ca.id).all()
        }

        new_categories = {a['type'] for a in actions if a.get('checked')}

        # 新增尚未存在的任務；已存在者同步更新指派人/期限/說明
        for action in actions:
            atype = action.get('type')
            if not action.get('checked') or atype not in D7_TYPE_CATEGORY:
                continue
            due = _parse_date(action.get('due_date'))
            if atype not in existing:
                task = TaskService._create_without_commit(
                    source_type  = 'capa',
                    source_id    = ca.id,
                    category     = D7_TYPE_CATEGORY[atype],
                    assignee_id  = action.get('assignee_id'),
                    due_date     = due,
                    description  = action.get('description'),
                    part_nos     = action.get('part_nos'),
                )
                existing[atype] = task
            else:
                task = existing[atype]
                # 已完成/豁免的任務視為定案，不再回寫
                if task.status in ('pending', 'in_progress'):
                    task.assignee_id = action.get('assignee_id')
                    task.due_date    = due
                    task.description = action.get('description')
                    if action.get('part_nos') is not None:
                        task.part_nos = action.get('part_nos')

        # 取消勾選 → 依狀態決定是否刪除
        for atype, task in existing.items():
            if atype not in new_categories:
                if task.status == 'pending':
                    db.session.delete(task)
                elif task.status == 'in_progress':
                    raise ValueError(
                        f'任務「{task.title}」正在進行中，請先完成或豁免後再取消勾選'
                    )
                elif task.status in ('completed', 'waived'):
                    raise ValueError(
                        f'任務「{task.title}」{TASK_STATUS_LABELS[task.status]}，不可取消勾選'
                    )

        # 更新 JSON 快照
        ca.d7_actions = actions

    # ── D6 gate 檢查 ─────────────────────────────────────────
    @staticmethod
    def check_d6_gate(capa_id: int) -> bool:
        ca = CorrectiveAction.active_query().filter_by(id=capa_id).first()
        return bool(ca and _d6_verification_passed(ca))

    # ── 步驟完成度檢查 ────────────────────────────────────────
    @staticmethod
    def _missing_close_items(ca: CorrectiveAction) -> List[str]:
        """回傳該嚴格度下結案前尚缺的項目名稱。
        不含 D6（另有專屬 gate）與 D8（於結案動作時填寫）。"""
        progress = CAPAService._calc_progress(ca)
        steps = rigor_steps(ca.rigor)
        missing = [
            D_STEP_LABELS[s] for s in steps
            if s not in (6, 8) and not progress['step_status'][str(s)]
        ]
        # 簡化流程沒有 D1 團隊分頁，但仍須指定一位負責人
        if 1 not in steps and not ca.d1_leader_id:
            missing.insert(0, '負責人')
        # D6 本身由專屬 gate 檢查，暫時對策的處置在此另列
        if _requires_full_rules(ca) and not _ica_disposed(ca):
            missing.append('暫時對策解除')
        return missing

    @staticmethod
    def get_missing_step_labels(capa_id: int) -> List[str]:
        ca = CorrectiveAction.active_query().filter_by(id=capa_id).first()
        if not ca:
            return []
        return CAPAService._missing_close_items(ca)

    # ── D8 結案 ──────────────────────────────────────────────
    @staticmethod
    def close(
        capa_id: int,
        confirmation: str,
        *,
        actor_id: Optional[int],
        follow_up_due: Optional[date] = None,
    ) -> Dict[str, Any]:
        """follow_up_due：結案後效果追蹤日（選填），須晚於今天、兩年內。"""
        if follow_up_due is not None:
            validate_follow_up_due(follow_up_due, date.today())
        try:
            ca = db.session.execute(
                db.select(CorrectiveAction)
                .where(CorrectiveAction.id == capa_id, CorrectiveAction.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if not ca:
                raise NotFoundError('CAPA 不存在')
            if ca.status == '已結案':
                raise APIError('此 CAPA 已結案', code='INVALID_STATE', status_code=409)

            ncmr, complaint, linked = CAPAService._lock_close_sources(ca)
            old_value = {
                'capa': CAPAService._audit_snapshot(ca),
                'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
            }

        # D6 gate
            if not _d6_verification_passed(ca):
                raise APIError('D6 驗證尚未通過，無法結案', code='CAPA_GATE_BLOCKED', status_code=409)

            if not effectiveness_filled(confirmation):
                raise ValueError('D8 效果確認為必填，請填寫追蹤期間、結果與是否再發生')

        # 步驟完成度 gate：所有步驟（依嚴格度）皆須完成，避免結案後進度未達 100%
            missing = CAPAService._missing_close_items(ca)
            if missing:
                raise APIError(
                    f'以下步驟尚未完成，無法結案：{"、".join(missing)}',
                    code='CAPA_GATE_BLOCKED',
                    status_code=409,
                )

        # 任務 gate
            gate = TaskService.check_close_gate('capa', capa_id)
            if not gate['can_close']:
                blocking = [t['title'] for t in gate['blocking_tasks']]
                raise APIError(
                    f'以下橫展任務尚未完成或豁免，無法結案：{", ".join(blocking)}',
                    code='CAPA_GATE_BLOCKED',
                    status_code=409,
                )

            ca.status = '已結案'
            ca.d8_confirmation = confirmation
            ca.d8_close_date = date.today()
            ca.closed_at = datetime.now(timezone.utc)
            ca.follow_up_due = follow_up_due

        # CAPA 結案時，若來源為 NCMR，自動更新 NCMR 狀態為「矯正完成」
            if ncmr:
                if ncmr and ncmr.status == '矯正中':
                    ncmr.status = '矯正完成'

        # 若來源為客訴，同步將客訴狀態設為已結案
            if complaint:
                if complaint:
                    complaint.status = '已結案'
        # 其他關聯到此 CAPA 的客訴（共用 8D）一併結案
            for linked_complaint in linked:
                linked_complaint.status = '已結案'

            AuditService.record(
                actor_id=actor_id,
                action='close',
                module='CAPA',
                record_id=ca.id,
                old_value=old_value,
                new_value={
                    'capa': CAPAService._audit_snapshot(ca),
                    'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                    'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
                    'follow_up_due': follow_up_due,
                },
            )
            result = CAPAService._to_dict(ca)
            db.session.commit()
            return result
        except Exception:
            db.session.rollback()
            raise

    # ── 結案後效果追蹤 ───────────────────────────────────────
    @staticmethod
    def record_follow_up(
        capa_id: int, verdict: str, result: str, *, actor_id: Optional[int],
    ) -> Dict[str, Any]:
        """登錄結案後的效果追蹤結果；判定為「再發生」時由使用者決定是否重新開啟。"""
        result = (result or '').strip()
        if verdict not in FOLLOW_UP_VERDICTS:
            raise ValueError('追蹤判定必須為「有效」或「再發生」')
        if not result:
            raise ValueError('請填寫追蹤結果')
        if len(result) > FOLLOW_UP_RESULT_MAX:
            raise ValueError(f'追蹤結果不可超過 {FOLLOW_UP_RESULT_MAX} 字')
        try:
            ca = db.session.execute(
                db.select(CorrectiveAction)
                .where(CorrectiveAction.id == capa_id, CorrectiveAction.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if not ca:
                raise NotFoundError('CAPA 不存在')
            if ca.status != '已結案' or not ca.follow_up_due:
                raise APIError('此 CAPA 沒有待登錄的效果追蹤', code='INVALID_STATE', status_code=409)
            if ca.follow_up_done_date:
                raise APIError('效果追蹤已登錄，不可重複登錄', code='INVALID_STATE', status_code=409)

            ca.follow_up_verdict = verdict
            ca.follow_up_result = result
            ca.follow_up_done_date = date.today()
            ca.follow_up_by_id = actor_id
            AuditService.record(
                actor_id=actor_id,
                action='follow_up',
                module='CAPA',
                record_id=ca.id,
                old_value={'follow_up_due': ca.follow_up_due},
                new_value={'follow_up_due': ca.follow_up_due, 'verdict': verdict, 'result': result},
            )
            data = CAPAService._to_dict(ca)
            db.session.commit()
            return data
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def follow_ups_due(*, limit: int = 100) -> List[Dict[str, Any]]:
        """已結案、尚未登錄追蹤且追蹤日在 FOLLOW_UP_REMIND_DAYS 天內（含已逾期）的 CAPA。"""
        today = date.today()
        items = CorrectiveAction.active_query().options(
            joinedload(CorrectiveAction.leader),
            joinedload(CorrectiveAction.owner),
        ).filter(
            CorrectiveAction.status == '已結案',
            CorrectiveAction.follow_up_due.isnot(None),
            CorrectiveAction.follow_up_done_date.is_(None),
            CorrectiveAction.follow_up_due <= today + timedelta(days=FOLLOW_UP_REMIND_DAYS),
        ).order_by(CorrectiveAction.follow_up_due.asc(), CorrectiveAction.id).limit(limit).all()
        return CAPAService._to_list_dicts(items)

    @staticmethod
    def _lock_close_sources(
        ca: CorrectiveAction,
    ) -> tuple[Optional[NCMR], Optional[CustomerComplaint], List[CustomerComplaint]]:
        """鎖定結案／重新開啟時會連動狀態的來源單：(NCMR, 來源客訴, 其他關聯客訴)。"""
        ncmr = None
        complaint = None
        if ca.ncmr_id:
            ncmr = db.session.execute(
                db.select(NCMR)
                .where(NCMR.id == ca.ncmr_id, NCMR.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
        elif ca.source_type == 'complaint' and ca.source_id:
            complaint = db.session.execute(
                db.select(CustomerComplaint)
                .where(
                    CustomerComplaint.id == ca.source_id,
                    CustomerComplaint.deleted_at.is_(None),
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
        linked = CAPAService._lock_linked_complaints(ca, exclude=complaint)
        return ncmr, complaint, linked

    # ── 重新開啟 ─────────────────────────────────────────────
    @staticmethod
    def reopen(capa_id: int, reason: str, *, actor_id: Optional[int]) -> Dict[str, Any]:
        """已結案的 CAPA 重新開啟：清除 D8 結案資料，來源單回到處理中。

        各步驟內容（含 D6 驗證）保留，由使用者視重開原因自行修正後再結案。"""
        reason = (reason or '').strip()
        if not reason:
            raise ValueError('請填寫重新開啟原因')
        if len(reason) > REOPEN_REASON_MAX:
            raise ValueError(f'重新開啟原因不可超過 {REOPEN_REASON_MAX} 字')
        try:
            ca = db.session.execute(
                db.select(CorrectiveAction)
                .where(CorrectiveAction.id == capa_id, CorrectiveAction.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if not ca:
                raise NotFoundError('CAPA 不存在')
            if ca.status != '已結案':
                raise APIError('只有已結案的 CAPA 可以重新開啟', code='INVALID_STATE', status_code=409)

            ncmr, complaint, linked = CAPAService._lock_close_sources(ca)
            old_value = {
                'capa': CAPAService._audit_snapshot(ca),
                'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
                'd8_close_date': ca.d8_close_date,
                'd8_confirmation': ca.d8_confirmation,
                'follow_up': {
                    'due': ca.follow_up_due, 'verdict': ca.follow_up_verdict,
                    'done_date': ca.follow_up_done_date,
                },
            }

            ca.status = '進行中'
            ca.d8_confirmation = None
            ca.d8_close_date = None
            ca.closed_at = None
            # 追蹤屬於該次結案；重新結案時再重新設定（歷程留在操作日誌）
            ca.follow_up_due = None
            ca.follow_up_result = None
            ca.follow_up_verdict = None
            ca.follow_up_done_date = None
            ca.follow_up_by_id = None

            # 結案時由 CAPA 帶動的來源狀態一併退回；NCMR 已由使用者另行結案者不動
            if ncmr and ncmr.status == '矯正完成':
                ncmr.status = '矯正中'
            for c in ([complaint] if complaint else []) + linked:
                if c.status == '已結案':
                    c.status = '處理中'

            AuditService.record(
                actor_id=actor_id,
                action='reopen',
                module='CAPA',
                record_id=ca.id,
                old_value=old_value,
                new_value={
                    'capa': CAPAService._audit_snapshot(ca),
                    'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                    'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
                    'reason': reason,
                },
            )
            result = CAPAService._to_dict(ca)
            db.session.commit()
            return result
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _reopen_history(capa_id: int) -> List[Dict[str, Any]]:
        """重新開啟紀錄（新到舊），供明細畫面顯示原因。"""
        logs = (
            AuditLog.query
            .options(joinedload(AuditLog.user))
            .filter_by(module='CAPA', action='reopen', record_id=capa_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .all()
        )
        return [
            {
                'reopened_at': log.created_at.isoformat() if log.created_at else None,
                'user': log.user.username if log.user else None,
                'reason': (log.new_value or {}).get('reason'),
                'previous_close_date': (log.old_value or {}).get('d8_close_date'),
            }
            for log in logs
        ]

    # ── 刪除 ─────────────────────────────────────────────────
    @staticmethod
    def delete(capa_id: int, reason: str, *, actor_id: Optional[int]) -> bool:
        """軟刪除進行中的 CAPA，原因必填並寫入稽核紀錄。
        來源 NCMR／客訴退回「待處理」；有進行中的橫展任務時擋下，避免任務失去所屬單據。"""
        reason = (reason or '').strip()
        if not reason:
            raise ValueError('請填寫刪除原因')
        if len(reason) > DELETE_REASON_MAX:
            raise ValueError(f'刪除原因不可超過 {DELETE_REASON_MAX} 字')
        try:
            ca = db.session.execute(
                db.select(CorrectiveAction)
                .where(CorrectiveAction.id == capa_id, CorrectiveAction.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if not ca:
                raise NotFoundError('CAPA 不存在')
            # 已結案的單據是品質紀錄；刪除還會讓來源 NCMR／客訴退回「待處理」，一律擋下
            if ca.status == '已結案':
                raise APIError(
                    '已結案的 CAPA 不可刪除；如需修改請先重新開啟',
                    code='INVALID_STATE',
                    status_code=409,
                )
            # 進行中的橫展任務若隨單刪除會變成孤兒，須先完成或豁免
            busy = ActionTask.query.filter_by(
                source_type='capa', source_id=capa_id, status='in_progress',
            ).order_by(ActionTask.id).all()
            if busy:
                names = '、'.join(f'「{t.title}」' for t in busy)
                raise APIError(
                    f'橫展任務{names}正在進行中，請先完成或豁免後再刪除',
                    code='INVALID_STATE',
                    status_code=409,
                )
            complaint = None
            ncmr = None
        # 若來源為客訴，將客訴狀態回退為待處理並清空 related_capa_id
            if ca.source_type == 'complaint' and ca.source_id:
                complaint = db.session.execute(
                    db.select(CustomerComplaint)
                    .where(CustomerComplaint.id == ca.source_id, CustomerComplaint.deleted_at.is_(None))
                    .with_for_update()
                    .execution_options(populate_existing=True)
                ).scalar_one_or_none()
            if ca.source_type == 'ncmr' and (ca.source_id or ca.ncmr_id):
                ncmr = db.session.execute(
                    db.select(NCMR)
                    .where(NCMR.id == (ca.source_id or ca.ncmr_id), NCMR.deleted_at.is_(None))
                    .with_for_update()
                    .execution_options(populate_existing=True)
                ).scalar_one_or_none()
            linked = CAPAService._lock_linked_complaints(ca, exclude=complaint)
            old_value = {
                'capa': CAPAService._audit_snapshot(ca),
                'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
            }
            for unlinked in ([complaint] if complaint else []) + linked:
                unlinked.status = '待處理'
                unlinked.related_capa_id = None
            if ncmr and ncmr.related_capa_id == ca.id:
                ncmr.related_capa_id = None
                ncmr.related_capa_source = None
                ncmr.status = '待處理'

        # 同步刪除關聯任務（pending 狀態）
            ActionTask.query.filter_by(
                source_type='capa', source_id=capa_id, status='pending'
            ).delete(synchronize_session=False)
        # 軟刪除：設定 deleted_at 時間戳，而非真正 DELETE
            ca.soft_delete()
            AuditService.record(
                actor_id=actor_id,
                action='delete',
                module='CAPA',
                record_id=ca.id,
                old_value=old_value,
                new_value={
                    'capa': CAPAService._audit_snapshot(ca),
                    'source': CAPAService._source_audit_snapshot(ncmr or complaint),
                    'linked_complaints': [CAPAService._source_audit_snapshot(c) for c in linked],
                    'reason': reason,
                },
            )
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _lock_linked_complaints(
        ca: CorrectiveAction,
        exclude: Optional[CustomerComplaint] = None,
    ) -> List[CustomerComplaint]:
        """鎖定以「關聯既有 CAPA」掛到此 CAPA 的其他客訴（來源客訴另行處理）。"""
        q = (
            db.select(CustomerComplaint)
            .where(
                CustomerComplaint.related_capa_id == ca.id,
                CustomerComplaint.deleted_at.is_(None),
            )
            .order_by(CustomerComplaint.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if exclude is not None:
            q = q.where(CustomerComplaint.id != exclude.id)
        return list(db.session.execute(q).scalars())

    @staticmethod
    def _audit_snapshot(ca: CorrectiveAction) -> Dict[str, Any]:
        """僅保留狀態與關聯等稽核所需欄位，避免寫入敏感自由文字。"""
        return {
            'id': ca.id,
            'status': ca.status,
            'source_type': ca.source_type,
            'source_id': ca.source_id,
            'ncmr_id': ca.ncmr_id,
            'deleted_at': ca.deleted_at,
            'closed_at': ca.closed_at,
        }

    @staticmethod
    def _source_audit_snapshot(source) -> Optional[Dict[str, Any]]:
        if isinstance(source, NCMR):
            return {
                'module': 'NCMR',
                'id': source.id,
                'status': source.status,
                'related_capa_id': source.related_capa_id,
                'related_capa_source': source.related_capa_source,
                'deleted_at': source.deleted_at,
            }
        if isinstance(source, CustomerComplaint):
            return {
                'module': '客訴',
                'id': source.id,
                'status': source.status,
                'related_capa_id': source.related_capa_id,
                'related_rework_id': source.related_rework_id,
                'deleted_at': source.deleted_at,
            }
        return None

    # ── 進度計算 ─────────────────────────────────────────────
    @staticmethod
    def _calc_progress(ca: CorrectiveAction) -> Dict[str, Any]:
        steps = rigor_steps(ca.rigor)
        # D4 視為完成：根本原因或分析工具（5Why／魚骨圖）任一有內容
        d4_tool_filled = (
            any(
                (w.get('why') or w.get('answer'))
                for w in (ca.d4_five_why or []) if isinstance(w, dict)
            )
            or any(v for v in (ca.d4_fishbone or {}).values() if v)
        )
        # 已確認步驟為 NULL：新判定上線前建立的舊單據，沿用舊規則
        legacy = ca.confirmed_steps is None

        def confirmed(step: str) -> bool:
            return legacy or step in ca.confirmed_steps

        # 完整 8D 新單據須分別找出發生原因與流出原因，並各有對策；D6 須處置暫時對策
        needs_escape = _requires_full_rules(ca)

        completed = []
        if confirmed('D0') and (ca.d0_symptom or ca.d0_severity): completed.append(0)
        if ca.d1_leader_id:                    completed.append(1)
        # 有 D0 分頁時 D2 What 可留空，沿用 D0 症狀描述
        has_what = ca.d2_what or (0 in steps and ca.d0_symptom)
        if confirmed('D2') and has_what:      completed.append(2)
        if ca.d3_action or ca.d3_not_required: completed.append(3)
        if (ca.d4_root_cause or d4_tool_filled) and (not needs_escape or ca.d4_escape_cause):
            completed.append(4)
        if ca.d5_action and (not needs_escape or ca.d5_escape_action):
            completed.append(5)
        if _d6_verification_passed(ca) and (not needs_escape or _ica_disposed(ca)):
            completed.append(6)
        if _any_d7_checked(ca.d7_actions) or ca.d7_not_required: completed.append(7)
        if effectiveness_filled(ca.d8_confirmation): completed.append(8)

        done_steps = [s for s in steps if s in completed]
        pct = round(len(done_steps) / len(steps) * 100) if steps else 0
        return {
            'total_steps':     len(steps),
            'completed_steps': len(done_steps),
            'percent':         pct,
            'step_status':     {str(s): (s in completed) for s in range(9)},
        }

    # ── 序列化（列表用）─────────────────────────────────────
    @staticmethod
    def _list_source_key(ca: CorrectiveAction) -> tuple[Optional[str], Optional[int]]:
        """清單顯示要取哪一筆來源資料：(來源種類, 識別碼)。"""
        if ca.source_type == 'ncmr' or ca.ncmr_id:
            return 'ncmr', (ca.source_id or ca.ncmr_id)
        if ca.source_type == 'complaint':
            return 'complaint', ca.source_id
        return None, None

    @staticmethod
    def _to_list_dicts(items: List[CorrectiveAction]) -> List[Dict[str, Any]]:
        """整批序列化：來源（NCMR／客訴）一次撈完，避免每列各查一次。"""
        ncmr_map, complaint_map = CAPAService._load_list_sources(items)
        return [CAPAService._to_list_dict(ca, ncmr_map, complaint_map) for ca in items]

    @staticmethod
    def _load_list_sources(
        items: List[CorrectiveAction],
    ) -> tuple[Dict[int, NCMR], Dict[int, CustomerComplaint]]:
        """一次撈出清單內所有 CAPA 的來源 NCMR／客訴，回傳 (ncmr_map, complaint_map)。"""
        ncmr_ids, complaint_ids = set(), set()
        for ca in items:
            kind, sid = CAPAService._list_source_key(ca)
            if sid is None:
                continue
            (ncmr_ids if kind == 'ncmr' else complaint_ids).add(sid)

        ncmr_map = {
            n.id: n for n in NCMR.active_query().filter(NCMR.id.in_(ncmr_ids)).all()
        } if ncmr_ids else {}
        complaint_map = {
            c.id: c for c in
            CustomerComplaint.active_query().filter(CustomerComplaint.id.in_(complaint_ids)).all()
        } if complaint_ids else {}
        return ncmr_map, complaint_map

    @staticmethod
    def _to_list_dict(
        ca: CorrectiveAction,
        ncmr_map: Optional[Dict[int, NCMR]] = None,
        complaint_map: Optional[Dict[int, CustomerComplaint]] = None,
    ) -> Dict[str, Any]:
        """單筆序列化。給了 *_map 就從批次結果取，否則自行查詢（單筆呼叫用）。"""
        # 依來源類型取得「廠商/客戶」與「不良描述」，供清單顯示
        vendor = None
        description = None
        kind, source_id = CAPAService._list_source_key(ca)
        if kind == 'ncmr' and source_id is not None:
            ncmr = (
                ncmr_map.get(source_id) if ncmr_map is not None
                else NCMR.active_query().filter_by(id=source_id).first()
            )
            if ncmr:
                vendor      = ncmr.vendor
                description = ncmr.description
        elif kind == 'complaint' and source_id is not None:
            c = (
                complaint_map.get(source_id) if complaint_map is not None
                else CustomerComplaint.active_query().filter_by(id=source_id).first()
            )
            if c:
                vendor      = c.customer       # 客訴以客戶名稱對應「廠商」欄
                description = c.description
        return {
            'id':              ca.id,
            'no':              ca.eight_d_number,
            'source_type':     ca.source_type,
            'source_id':       ca.source_id,
            'rigor':           ca.rigor,
            'status':          ca.status,
            'severity':        ca.d0_severity,
            'owner':           ca.leader.name if ca.leader else (ca.owner.name if ca.owner else ''),
            'create_date':     ca.created_at.isoformat() if ca.created_at else None,
            'deadline':        ca.d0_deadline.isoformat() if ca.d0_deadline else None,
            # 進行中單據距目標結案日的天數（負數為逾期）；已結案或未設定為 None
            'days_to_deadline': (
                (ca.d0_deadline - date.today()).days
                if ca.status == '進行中' and ca.d0_deadline else None
            ),
            'progress_percent': CAPAService._calc_progress(ca)['percent'],
            'vendor':          vendor,
            'ncmr_description': description,
            'follow_up_due':   ca.follow_up_due.isoformat() if ca.follow_up_due else None,
            'follow_up_verdict': ca.follow_up_verdict,
            # 已結案且尚未登錄追蹤時，距追蹤日的天數（負數為逾期）；其餘為 None
            'days_to_follow_up': (
                (ca.follow_up_due - date.today()).days
                if ca.status == '已結案' and ca.follow_up_due and not ca.follow_up_done_date else None
            ),
        }

    # ── 序列化（明細用）─────────────────────────────────────
    @staticmethod
    def _to_dict(ca: CorrectiveAction) -> Dict[str, Any]:
        progress = CAPAService._calc_progress(ca)
        # 取得來源資訊
        source_info = {}
        if ca.source_type == 'ncmr' and ca.ncmr_id:
            n = NCMR.active_query().filter_by(id=ca.source_id or ca.ncmr_id).first()
            if n:
                source_info = {
                    'ncmr_no':       n.ncmr_number,
                    'vendor':        n.vendor,
                    'material':      n.material,
                    'spec':          n.product_info,
                    'defect':        n.description,
                    'defect_detail': n.defect_detail,
                    'source':        n.source,
                    'total_qty':     n.quantity,
                    'defect_qty':    n.defect_quantity,
                    'ncmr_date':     n.date.isoformat() if n.date else None,
                }
        elif ca.source_type == 'complaint':
            c = CustomerComplaint.active_query().filter_by(id=ca.source_id).first()
            if c:
                source_info = {
                    'complaint_no': c.complaint_no,
                    'customer':     c.customer,
                    'material':     c.material,
                    'spec':         c.spec,
                    'defect':       c.description,
                }

        tasks = TaskService.list_by_source('capa', ca.id)
        step_values = step_field_values(ca)
        # 共用此 CAPA 的所有客訴（含來源客訴與後續關聯者）
        linked_complaints = [
            {
                'id':           c.id,
                'complaint_no': c.complaint_no,
                'customer':     c.customer,
                'material':     c.material,
                'spec':         c.spec,
                'status':       c.status,
            }
            for c in CustomerComplaint.active_query()
            .filter(CustomerComplaint.related_capa_id == ca.id)
            .order_by(CustomerComplaint.id)
        ]

        return {
            'id':              ca.id,
            'no':              ca.eight_d_number,
            'source_type':     ca.source_type,
            'source_id':       ca.source_id,
            'source_info':     source_info,
            'linked_complaints': linked_complaints,
            'rigor':           ca.rigor,
            'status':          ca.status,
            'progress':        progress,
            # D0–D7 可編輯欄位與各分頁的內容指紋（多人同時編輯保護）
            **step_values,
            'section_versions': section_versions(step_values),
            'D1_leader_name': ca.leader.name if ca.leader else None,
            'D1_champion_name': ca.champion.name if ca.champion else None,
            'tasks':      tasks,
            # D8
            'D8_close_date':   ca.d8_close_date.isoformat() if ca.d8_close_date else None,
            'D8_confirmation': ca.d8_confirmation,
            'follow_up': {
                'due':       ca.follow_up_due.isoformat() if ca.follow_up_due else None,
                'verdict':   ca.follow_up_verdict,
                'result':    ca.follow_up_result,
                'done_date': ca.follow_up_done_date.isoformat() if ca.follow_up_done_date else None,
                'by':        ca.follow_up_by.username if ca.follow_up_by else None,
            },
            # 時間戳
            'created_at': ca.created_at.isoformat() if ca.created_at else None,
            'closed_at':  ca.closed_at.isoformat() if ca.closed_at else None,
            'reopen_history': CAPAService._reopen_history(ca.id),
        }


# ── 工具函數 ─────────────────────────────────────────────────
def _iso(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None


def step_field_values(ca: CorrectiveAction) -> Dict[str, Any]:
    """D0–D7 可編輯欄位（API 格式）；明細回傳與內容指紋共用，確保兩邊算法一致。"""
    return {
        # D0
        'D0_symptom':   ca.d0_symptom,
        'D0_criteria':  ca.d0_criteria,
        'D0_severity':  ca.d0_severity,
        'D0_deadline':  _iso(ca.d0_deadline),
        'D0_emergency_action': ca.d0_emergency_action,
        # D1
        'D1_champion_id': ca.d1_champion_id,
        'D1_leader_id':   ca.d1_leader_id,
        'D1_members':     ca.d1_members,
        # D2
        'D2_what':     ca.d2_what, 'D2_where': ca.d2_where,
        'D2_when':     ca.d2_when, 'D2_who':   ca.d2_who,
        'D2_why':      ca.d2_why,  'D2_how':   ca.d2_how,
        'D2_how_many': ca.d2_how_many,
        # D3
        'D3_action':        ca.d3_action,
        'D3_effective_date': _iso(ca.d3_effective_date),
        'D3_verification':  ca.d3_verification,
        'D3_containment':   ca.d3_containment or [],
        'D3_not_required':  bool(ca.d3_not_required),
        # D4
        'D4_tool':       ca.d4_tool,
        'D4_five_why':   ca.d4_five_why,
        'D4_fishbone':   ca.d4_fishbone,
        'D4_root_cause': ca.d4_root_cause,
        'D4_escape_cause': ca.d4_escape_cause,
        # D5
        'D5_action':       ca.d5_action,
        'D5_escape_action': ca.d5_escape_action,
        'D5_planned_date': _iso(ca.d5_planned_date),
        'D5_verify_plan':  ca.d5_verify_plan,
        # D6
        'D6_implement_date': _iso(ca.d6_implement_date),
        'D6_result':         ca.d6_result,
        'D6_verified':       ca.d6_verified,
        'D6_ica_status':       ca.d6_ica_status,
        'D6_ica_removed_date': _iso(ca.d6_ica_removed_date),
        'D6_ica_keep_reason':  ca.d6_ica_keep_reason,
        # D7
        'D7_actions': ca.d7_actions or [],
        'D7_not_required': bool(ca.d7_not_required),
        # 嚴格度（D0 與基本資訊列會一起儲存）
        'rigor': ca.rigor,
    }


def validate_follow_up_due(due: date, today: date) -> None:
    """效果追蹤日須晚於今天，且不超過 FOLLOW_UP_MAX_DAYS 天。"""
    if due <= today:
        raise ValueError('效果追蹤日須晚於今天')
    if due > today + timedelta(days=FOLLOW_UP_MAX_DAYS):
        raise ValueError('效果追蹤日不可超過結案後兩年')


def target_deadline(opened: date, severity: Optional[str]) -> Optional[date]:
    """依嚴重度推算目標結案日；嚴重度未知時回傳 None。"""
    days = SEVERITY_TARGET_DAYS.get(severity or '')
    return opened + timedelta(days=days) if days else None


def _opened_date(ca: CorrectiveAction) -> date:
    """CAPA 開立日（本地日期）。建立時間存的是本地時間；帶時區時轉成本地。"""
    created = ca.created_at
    if created is None:
        return date.today()
    return created.astimezone().date() if created.tzinfo else created.date()

def _requires_full_rules(ca: CorrectiveAction) -> bool:
    """完整 8D 且為新判定上線後建立的單據（已確認步驟不為 NULL）才套用較嚴格的完成規則。"""
    return ca.confirmed_steps is not None and rigor_steps(ca.rigor) == RIGOR_STEPS['完整8D']


def _d6_verification_missing(ca: CorrectiveAction) -> List[str]:
    """勾選驗證通過所需、但尚未填寫的 D6 欄位。

    新單據一律須有驗證結果；完整 8D 另須實施日期。舊單據（已確認步驟為 NULL）
    沿用舊規則只看勾選，但使用者動到 D6 時仍須補齊驗證結果。"""
    missing = []
    if not (ca.d6_result or '').strip():
        missing.append('驗證結果')
    if _requires_full_rules(ca) and not ca.d6_implement_date:
        missing.append('實施日期')
    return missing


def _d6_verification_passed(ca: CorrectiveAction) -> bool:
    """D6 驗證是否成立（結案關卡與進度共用）。"""
    if not ca.d6_verified:
        return False
    if ca.confirmed_steps is None:   # 舊單據沿用舊規則
        return True
    return not _d6_verification_missing(ca)


def _ica_disposed(ca: CorrectiveAction) -> bool:
    """D3 有暫時對策時，D6 須記錄其處置：已解除（附日期）或持續保留（附原因）。"""
    has_interim = not ca.d3_not_required and bool(ca.d3_action)
    if not has_interim:
        return True
    if ca.d6_ica_status == '已解除':
        return ca.d6_ica_removed_date is not None
    if ca.d6_ica_status == '持續保留':
        return bool((ca.d6_ica_keep_reason or '').strip())
    return False


def _parse_qty(value, label: str) -> Optional[int]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        qty = int(str(value).strip())
    except ValueError:
        raise ValueError(f'圍堵數量：{label}須為非負整數') from None
    if qty < 0:
        raise ValueError(f'圍堵數量：{label}須為非負整數')
    return qty


def _clean_containment(rows) -> List[Dict[str, Any]]:
    """驗證並整理 D3 圍堵數量表；數量與處置皆空白的列（例如預設地點）不儲存。"""
    if rows is None:
        return []
    if not isinstance(rows, list) or len(rows) > MAX_CONTAINMENT_ROWS:
        raise ValueError(f'圍堵數量格式錯誤（最多 {MAX_CONTAINMENT_ROWS} 列）')
    cleaned = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('圍堵數量格式錯誤')
        location = str(row.get('location') or '').strip()
        suspect = _parse_qty(row.get('suspect_qty'), '可疑數量')
        inspected = _parse_qty(row.get('inspected_qty'), '已檢數量')
        ng = _parse_qty(row.get('ng_qty'), '不良數量')
        disposition = str(row.get('disposition') or '').strip()
        if suspect is None and inspected is None and ng is None and not disposition:
            continue
        if not location:
            raise ValueError('圍堵數量：有數量的列須填寫地點')
        if suspect is not None and inspected is not None and inspected > suspect:
            raise ValueError(f'圍堵數量（{location}）：已檢數量不可大於可疑數量')
        if inspected is not None and ng is not None and ng > inspected:
            raise ValueError(f'圍堵數量（{location}）：不良數量不可大於已檢數量')
        cleaned.append({
            'location': location, 'suspect_qty': suspect, 'inspected_qty': inspected,
            'ng_qty': ng, 'disposition': disposition,
        })
    return cleaned


def _any_d7_checked(actions) -> bool:
    return any(isinstance(a, dict) and a.get('checked') for a in actions or [])


MAX_CRITERIA = 20
MAX_TEAM_MEMBERS = 30
_PERSON_FIELDS = (('D1_champion_id', 'Champion'), ('D1_leader_id', '負責人'))


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_step_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    """步驟儲存的欄位檢查：嚴重度須為既定選項、人員須存在、清單欄位格式正確。

    回傳整理後的副本（空字串的人員／嚴重度視為清空、成員去重）；不合法時拋 ValueError，
    避免錯誤值存進資料庫，或因外鍵不存在在提交時才失敗變成 500。"""
    data = dict(data)

    if 'D0_severity' in data:
        severity = data['D0_severity'] or None
        if severity is not None and severity not in SEVERITY_RIGOR_MAP:
            raise ValueError(f'嚴重度無效：{severity}，必須為 {"／".join(SEVERITY_RIGOR_MAP)}')
        data['D0_severity'] = severity

    if 'D0_criteria' in data:
        criteria = data['D0_criteria'] or []
        if not isinstance(criteria, list) or not all(isinstance(c, str) for c in criteria):
            raise ValueError('判斷準則格式錯誤，須為文字清單')
        if len(criteria) > MAX_CRITERIA:
            raise ValueError(f'判斷準則最多 {MAX_CRITERIA} 條')
        data['D0_criteria'] = criteria

    person_ids: Dict[str, int] = {}
    for key, label in _PERSON_FIELDS:
        if key not in data:
            continue
        value = data[key]
        if value in (None, ''):
            data[key] = None
            continue
        if not _is_int(value):
            raise ValueError(f'{label}格式錯誤')
        person_ids[label] = value

    members: List[int] = []
    if 'D1_members' in data:
        raw = data['D1_members'] or []
        if not isinstance(raw, list) or not all(_is_int(m) for m in raw):
            raise ValueError('團隊成員格式錯誤，須為人員代號清單')
        members = list(dict.fromkeys(raw))   # 去重、保留順序
        if len(members) > MAX_TEAM_MEMBERS:
            raise ValueError(f'團隊成員最多 {MAX_TEAM_MEMBERS} 人')
        data['D1_members'] = members

    wanted = set(person_ids.values()) | set(members)
    if wanted:
        existing = {i for (i,) in db.session.query(Inspector.id).filter(Inspector.id.in_(wanted))}
        for label, pid in person_ids.items():
            if pid not in existing:
                raise ValueError(f'{label}不存在（人員代號 {pid}）')
        unknown = [m for m in members if m not in existing]
        if unknown:
            raise ValueError(f'團隊成員不存在（人員代號 {"、".join(map(str, unknown))}）')
    return data


def _setif(obj, attr: str, data: dict, key: str, transform=None) -> None:
    if key in data:
        val = data[key]
        if transform and val is not None:
            val = transform(val)
        setattr(obj, attr, val)


def _parse_date(val) -> Optional[date]:
    if not val:
        return None
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val))


def _coerce_date(val) -> date:
    """相容 route 已解析的 date 與舊呼叫端傳入的 YYYY-MM-DD 字串。"""
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val))
