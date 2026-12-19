"""CAPA 路由 — D0-D8 8D 流程 CRUD、步驟更新、Gate 檢查、結案"""
from flask import Blueprint, jsonify, request, send_file
from ..services import capa_audit, capa_similar
from ..services.capa_service import CAPAService, effectiveness_filled
from ..services.list_export import XLSX_MIMETYPE, export_filename
from ..services.task_service import TaskService
from ..errors import APIError
from ..utils import auth_required, bounded_int, parse_optional_date, parse_optional_int, api_error
from ..authorization import require_permission

capa_bp = Blueprint('capa', __name__)


# ── 列表 ─────────────────────────────────────────────────────
@capa_bp.route('/api/capas', methods=['GET'])
@auth_required
@require_permission('capa.view')
def list_capas(current_user):
    """GET /api/capas — CAPA 列表，支援多維篩選

    Query: source_type, status, date_from, date_to, q（關鍵字）, rigor, severity,
           overdue=1（只看逾期）, leader_id（負責人，品管人員代號）, page, per_page
    """
    try:
        result = CAPAService.list_capas(
            page     = bounded_int(request.args.get('page'), 1, 1, 1000000),
            per_page = bounded_int(request.args.get('per_page'), 20, 1, 100),
            **_list_filters(),
        )
        return jsonify(result), 200
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


@capa_bp.route('/api/capas/export', methods=['GET'])
@auth_required
@require_permission('capa.view')
def export_capas(current_user):
    """GET /api/capas/export — 依目前篩選條件匯出 CAPA 清單（Excel）"""
    try:
        output = CAPAService.export_list(**_list_filters())
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")
    return send_file(
        output,
        as_attachment=True,
        download_name=export_filename('矯正措施清單'),
        mimetype=XLSX_MIMETYPE,
    )


def _list_filters() -> dict:
    """列表與匯出共用的篩選參數（日期格式錯誤拋 ValueError）。"""
    return {
        'source_type': request.args.get('source_type') or None,
        'status':      request.args.get('status') or None,
        'date_from':   parse_optional_date(request.args.get('date_from'), 'date_from'),
        'date_to':     parse_optional_date(request.args.get('date_to'), 'date_to'),
        'keyword':     request.args.get('q') or None,
        'rigor':       request.args.get('rigor') or None,
        'severity':    request.args.get('severity') or None,
        'overdue':     request.args.get('overdue') in ('1', 'true'),
        'leader_id':   parse_optional_int(request.args.get('leader_id'), 'leader_id'),
    }


# ── 逾期查詢（Dashboard 用）──────────────────────────────────
@capa_bp.route('/api/capas/overdue', methods=['GET'])
@auth_required
@require_permission('capa.view')
def overdue_capas(current_user):
    """GET /api/capas/overdue — 依 D0 目標結案日計算逾期 CAPA"""
    from datetime import date
    from sqlalchemy.orm import joinedload
    from ..models import CorrectiveAction
    today = date.today()
    limit = bounded_int(request.args.get('limit'), 100, 1, 500)
    items = CorrectiveAction.active_query().options(
        joinedload(CorrectiveAction.leader),
        joinedload(CorrectiveAction.owner),
    ).filter(
        CorrectiveAction.status.in_(['進行中']),
        CorrectiveAction.d0_deadline.isnot(None),
        CorrectiveAction.d0_deadline < today,
    ).order_by(CorrectiveAction.d0_deadline.asc()).limit(limit).all()
    return jsonify(CAPAService._to_list_dicts(items)), 200


# ── 單筆明細 ─────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>', methods=['GET'])
@auth_required
@require_permission('capa.view')
def get_capa(current_user, capa_id: int):
    """GET /api/capas/<id> — CAPA 明細"""
    detail = CAPAService.get_detail(capa_id)
    if not detail:
        return api_error('CAPA 不存在', 404, code="NOT_FOUND")
    return jsonify(detail), 200


# ── 步驟更新 ─────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/step', methods=['PATCH'])
@auth_required
@require_permission('capa.edit')
def update_step(current_user, capa_id: int):
    """PATCH /api/capas/<id>/step — 更新任意 D0-D8 步驟欄位

    Body（所有欄位皆為選填，只傳需要更新的欄位）:
    {
      "D0_symptom": "...", "D0_severity": "Critical", "D0_deadline": "2025-06-30",
      "D1_champion_id": 3, "D1_leader_id": 5, "D1_members": [2, 4, 7],
      "D2_what": "...", "D2_where": "...", ...,
      "D3_action": "...", "D3_effective_date": "2025-05-01", "D3_verification": "...",
      "D4_tool": "5why", "D4_five_why": [...], "D4_fishbone": {...}, "D4_root_cause": "...",
      "D5_action": "...", "D5_planned_date": "2025-05-15", "D5_verify_plan": "...",
      "D6_implement_date": "2025-05-20", "D6_result": "...", "D6_verified": true,
      "D7_actions": [{"type": "pfmea", "checked": true, "assignee_id": 5, "due_date": "2025-06-01"}],
      "D8_confirmation": "..."
    }
    """
    data = request.get_json() or {}
    try:
        result = CAPAService.update_step(capa_id, data, actor_id=current_user.id)
        return jsonify(result), 200
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


# ── 異動歷程 ─────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/history', methods=['GET'])
@auth_required
@require_permission('capa.view')
def capa_history(current_user, capa_id: int):
    """GET /api/capas/<id>/history — 步驟修改、結案、重新開啟等異動紀錄（新到舊，最多 200 筆）"""
    if not CAPAService.get_detail(capa_id):
        return api_error('CAPA 不存在', 404, code="NOT_FOUND")
    return jsonify(capa_audit.capa_history(capa_id)), 200


# ── 同類問題 ─────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/similar', methods=['GET'])
@auth_required
@require_permission('capa.view')
def similar_capas(current_user, capa_id: int):
    """GET /api/capas/<id>/similar — 來源單的廠商／客戶、材質、規格、不良類別至少兩項相同
    （且含不良類別或規格）的其他 CAPA，最多 5 筆"""
    items = capa_similar.similar_capas(capa_id)
    if items is None:
        return api_error('CAPA 不存在', 404, code="NOT_FOUND")
    return jsonify(items), 200


# ── D6 Gate 檢查 ─────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/d6-gate', methods=['GET'])
@auth_required
@require_permission('capa.view')
def check_d6_gate(current_user, capa_id: int):
    """GET /api/capas/<id>/d6-gate — 查詢 D6 驗證是否通過"""
    passed = CAPAService.check_d6_gate(capa_id)
    return jsonify({'d6_passed': passed}), 200


# ── 結案 Gate 檢查 ────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/close-gate', methods=['GET'])
@auth_required
@require_permission('capa.view')
def check_close_gate(current_user, capa_id: int):
    """GET /api/capas/<id>/close-gate — 查詢 D8 結案 gate（任務狀態）"""
    gate = TaskService.check_close_gate('capa', capa_id)
    d6   = CAPAService.check_d6_gate(capa_id)
    missing = CAPAService.get_missing_step_labels(capa_id)
    gate['d6_passed'] = d6
    gate['missing_steps'] = missing
    gate['can_close'] = gate['can_close'] and d6 and not missing
    return jsonify(gate), 200


# ── D8 結案 ───────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/close', methods=['POST'])
@auth_required
@require_permission('capa.close')
def close_capa(current_user, capa_id: int):
    """POST /api/capas/<id>/close — D8 結案（需通過 D6 gate 與任務 gate）

    Body:
    {
      "D8_confirmation": "效果確認（必填：追蹤期間／批數、結果、是否再發生）",
      "follow_up_due": "2027-03-19"   // 結案後效果追蹤日（選填，須晚於今天）
    }
    """
    data = request.get_json() or {}
    confirmation = data.get('D8_confirmation') or ''
    if not effectiveness_filled(confirmation):
        return api_error('D8 效果確認為必填，請填寫追蹤期間、結果與是否再發生', 400, code="VALIDATION_ERROR")
    try:
        result = CAPAService.close(
            capa_id       = capa_id,
            confirmation  = confirmation,
            actor_id      = current_user.id,
            follow_up_due = parse_optional_date(data.get('follow_up_due'), '效果追蹤日'),
        )
        return jsonify(result), 200
    except APIError as e:
        return jsonify(e.to_dict()), e.status_code
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


# ── 結案後效果追蹤 ───────────────────────────────────────────
@capa_bp.route('/api/capas/follow-ups-due', methods=['GET'])
@auth_required
@require_permission('capa.view')
def capa_follow_ups_due(current_user):
    """GET /api/capas/follow-ups-due — 已結案、追蹤日在 7 天內或已過、尚未登錄追蹤的 CAPA"""
    limit = bounded_int(request.args.get('limit'), 100, 1, 500)
    return jsonify(CAPAService.follow_ups_due(limit=limit)), 200


@capa_bp.route('/api/capas/<int:capa_id>/follow-up', methods=['POST'])
@auth_required
@require_permission('capa.close')
def record_capa_follow_up(current_user, capa_id: int):
    """POST /api/capas/<id>/follow-up — 登錄效果追蹤

    Body: {"verdict": "有效" | "再發生", "result": "追蹤結果（必填）"}
    """
    data = request.get_json() or {}
    try:
        result = CAPAService.record_follow_up(
            capa_id, data.get('verdict'), data.get('result'), actor_id=current_user.id,
        )
        return jsonify(result), 200
    except APIError as e:
        return jsonify(e.to_dict()), e.status_code
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


# ── 重新開啟 ─────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/reopen', methods=['POST'])
@auth_required
@require_permission('capa.close')
def reopen_capa(current_user, capa_id: int):
    """POST /api/capas/<id>/reopen — 已結案 CAPA 重新開啟（清除 D8，來源單回到處理中）

    Body:
    {
      "reason": "重新開啟原因（必填，500 字內）"
    }
    """
    data = request.get_json() or {}
    try:
        result = CAPAService.reopen(
            capa_id,
            data.get('reason') or '',
            actor_id=current_user.id,
        )
        return jsonify(result), 200
    except APIError as e:
        return jsonify(e.to_dict()), e.status_code
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


# ── 刪除 ─────────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>', methods=['DELETE'])
@auth_required
@require_permission('capa.close')
def delete_capa(current_user, capa_id: int):
    """DELETE /api/capas/<id> — 刪除 CAPA（已結案或有進行中橫展任務不可刪；同步刪除未開始的橫展任務）

    Body:
    {
      "reason": "刪除原因（必填，500 字內）"
    }
    """
    data = request.get_json(silent=True)
    reason = data.get('reason') if isinstance(data, dict) else None
    try:
        CAPAService.delete(
            capa_id, reason if isinstance(reason, str) else '', actor_id=current_user.id,
        )
        return jsonify({'message': '刪除成功'}), 200
    except APIError as e:
        return jsonify(e.to_dict()), e.status_code
    except ValueError as e:
        return api_error(str(e), 400, code="VALIDATION_ERROR")


# ── 報表下載 ────────────────────────────────────────────────────
@capa_bp.route('/api/capas/<int:capa_id>/report/pdf', methods=['GET'])
@auth_required
@require_permission('capa.view')
def download_pdf(current_user, capa_id: int):
    """GET /api/capas/<id>/report/pdf — 下載 AIAG 8D 報表 PDF"""
    detail = CAPAService.get_detail(capa_id)
    if not detail:
        return api_error('CAPA 不存在', 404, code="NOT_FOUND")
    from flask import send_file
    from ..services.eightd_pdf import generate_8d_pdf
    buf = generate_8d_pdf(detail)
    filename = f"8D_{detail.get('no', capa_id)}.pdf"
    return send_file(
        buf,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=filename,
    )


@capa_bp.route('/api/capas/<int:capa_id>/report/excel', methods=['GET'])
@auth_required
@require_permission('capa.view')
def download_excel(current_user, capa_id: int):
    """GET /api/capas/<id>/report/excel — 下載 AIAG 8D 報表 Excel"""
    detail = CAPAService.get_detail(capa_id)
    if not detail:
        return api_error('CAPA 不存在', 404, code="NOT_FOUND")
    from flask import send_file
    from ..services.eightd_excel import generate_8d_excel
    buf = generate_8d_excel(detail)
    filename = f"8D_{detail.get('no', capa_id)}.xlsx"
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename,
    )
