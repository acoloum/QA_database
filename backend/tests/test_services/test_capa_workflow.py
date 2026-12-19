import datetime
import json

import pytest

from backend.models import ActionTask, AuditLog, CorrectiveAction, CustomerComplaint, Inspector, NCMR, User
from backend.services.audit_service import AuditService
from backend.services.capa_service import CAPAService
from backend.services.complaint_service import ComplaintService
from backend.utils import generate_token


def test_prepare_capa_source_rejects_duplicate_complaint_capa(app, db_session):
    """已有 CAPA 關聯的客訴不可再次開立 CAPA"""
    with app.app_context():
        complaint = CustomerComplaint(
            complaint_no='CC-TEST-001',
            customer='測試客戶',
            complaint_date=datetime.date(2026, 5, 1),
            material='AL6063',
            spec='40x3',
            description='尺寸不良',
            complaint_type='quality',
            related_capa_id=99,
        )
        db_session.add(complaint)
        db_session.commit()

        with pytest.raises(ValueError, match='已開立 CAPA'):
            ComplaintService.prepare_capa_source(complaint.id)


def test_delete_ncmr_capa_clears_ncmr_link_and_status(app, db_session):
    """刪除 NCMR 來源 CAPA 時需清除 NCMR 關聯，讓 NCMR 可重新開立 CAPA"""
    with app.app_context():
        ncmr = NCMR(
            ncmr_number='NCMR-TEST-DELETE',
            date=datetime.date(2026, 5, 1),
            source='進料',
            description='外徑超差',
            status='矯正中',
        )
        db_session.add(ncmr)
        db_session.flush()

        capa = CorrectiveAction(
            eight_d_number='CAPA-TEST-DELETE',
            source_type='ncmr',
            source_id=ncmr.id,
            ncmr_id=ncmr.id,
            status='進行中',
        )
        db_session.add(capa)
        db_session.flush()
        ncmr.related_capa_id = capa.id
        ncmr.related_capa_source = 'capa'
        db_session.commit()

        CAPAService.delete(capa.id, '重複開立', actor_id=None)

        refreshed = db_session.get(NCMR, ncmr.id)
        assert refreshed.related_capa_id is None
        assert refreshed.related_capa_source is None
        assert refreshed.status == '待處理'


def test_capa_update_step_d7_failure_rolls_back_all_changes(app, db_session):
    """D7 同步失敗時，CAPA 欄位與任務異動必須一起回滾。"""
    with app.app_context():
        capa = CorrectiveAction(
            eight_d_number='CAPA-D7-ATOMIC',
            status='進行中',
            d3_action='原始暫時對策',
        )
        task = ActionTask(
            task_no='TASK-D7-ATOMIC',
            source_type='capa',
            source_id=1,
            category='sop',
            title='更新 SOP',
            status='in_progress',
        )
        db_session.add(capa)
        db_session.flush()
        task.source_id = capa.id
        db_session.add(task)
        db_session.commit()

        with pytest.raises(ValueError, match='正在進行中'):
            CAPAService.update_step(
                capa.id,
                {
                    'D3_action': '不應保存的新對策',
                    'D7_actions': [
                        {'type': 'sop', 'checked': False},
                        {'type': 'training', 'checked': True, 'description': '不應建立的新任務'},
                    ],
                },
            )

        db_session.rollback()
        db_session.expire_all()
        persisted_capa = db_session.get(CorrectiveAction, capa.id)
        persisted_task = db_session.get(ActionTask, task.id)
        persisted_new_task = ActionTask.query.filter_by(
            source_type='capa', source_id=capa.id, category='training'
        ).first()
        assert persisted_capa.d3_action == '原始暫時對策'
        assert persisted_task is not None
        assert persisted_task.status == 'in_progress'
        assert persisted_new_task is None


@pytest.mark.parametrize('operation', ['close', 'delete'])
@pytest.mark.parametrize('audit_fails', [True, False])
def test_capa_http_mutation_has_exact_audit_or_atomic_rollback(
    client, db_session, monkeypatch, operation, audit_fails
):
    """稽核寫入失敗時，CAPA 結案與刪除的業務資料必須一併回滾。"""
    user = User(username=f'capa_atomic_{operation}', password='pw', role='admin', is_active=True)
    capa = CorrectiveAction(
        eight_d_number=f'CAPA-ATOMIC-{operation}',
        status='進行中',
        rigor='簡化5D',
        d2_what='問題',
        d3_action='暫時對策',
        d4_root_cause='真因',
        d5_action='永久對策', leader=Inspector(name='負責人'), d6_verified=True,
    )
    db_session.add_all([user, capa])
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)
    headers = {'Authorization': f'Bearer {token}'}

    def fail_audit(**_kwargs):
        raise RuntimeError('audit unavailable')

    if audit_fails:
        monkeypatch.setattr(AuditService, 'record', fail_audit)
    if operation == 'close':
        response = client.post(
            f'/api/capas/{capa.id}/close',
            json={'D8_confirmation': '確認結案'},
            headers=headers,
        )
    else:
        response = client.delete(f'/api/capas/{capa.id}', json={'reason': '重複開立'}, headers=headers)

    if not audit_fails:
        assert response.status_code == 200
        logs = AuditLog.query.all()
        assert len(logs) == 1
        assert (logs[0].user_id, logs[0].action, logs[0].module, logs[0].record_id) == (
            user.id, operation, 'CAPA', capa.id,
        )
        return

    assert response.status_code == 500
    assert response.get_json()['error']['code'] == 'INTERNAL_ERROR'
    db_session.expire_all()
    persisted = db_session.get(CorrectiveAction, capa.id)
    assert persisted.status == '進行中'
    assert persisted.deleted_at is None
    assert persisted.d8_confirmation is None
    assert AuditLog.query.count() == 0


def test_capa_close_serialization_failure_rolls_back_before_commit(
    client, db_session, monkeypatch
):
    """回應序列化失敗必須發生在 commit 前，不可回傳500卻已結案。"""
    user = User(username='capa_result_failure', password='pw', role='admin', is_active=True)
    capa = CorrectiveAction(
        eight_d_number='CAPA-RESULT-FAIL',
        status='進行中',
        rigor='簡化5D',
        d2_what='問題',
        d3_action='對策',
        d4_root_cause='真因',
        d5_action='永久對策', leader=Inspector(name='負責人'), d6_verified=True,
    )
    db_session.add_all([user, capa])
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)

    def fail_result(_capa):
        raise RuntimeError('serialization failed')

    monkeypatch.setattr(CAPAService, '_to_dict', fail_result)
    response = client.post(
        f'/api/capas/{capa.id}/close',
        json={'D8_confirmation': '確認結案'},
        headers={'Authorization': f'Bearer {token}'},
    )

    assert response.status_code == 500
    assert response.get_json()['error']['code'] == 'INTERNAL_ERROR'
    db_session.expire_all()
    persisted = db_session.get(CorrectiveAction, capa.id)
    assert persisted.status == '進行中'
    assert persisted.d8_confirmation is None
    assert AuditLog.query.count() == 0


def test_capa_close_audit_contains_ncmr_source_transition_without_secret(
    client, db_session
):
    """CAPA 結案稽核需同時證明 NCMR 在同一交易的狀態轉移。"""
    user = User(username='capa_ncmr_snapshot', password='pw', role='admin', is_active=True)
    ncmr = NCMR(
        ncmr_number='NCMR-CAPA-SNAPSHOT',
        status='矯正中',
        description='password=NCMR-SOURCE-SECRET',
    )
    db_session.add_all([user, ncmr])
    db_session.flush()
    capa = CorrectiveAction(
        eight_d_number='CAPA-NCMR-SNAPSHOT',
        source_type='ncmr',
        source_id=ncmr.id,
        ncmr_id=ncmr.id,
        status='進行中',
        rigor='簡化5D',
        d2_what='問題', d3_action='對策', d4_root_cause='真因', d5_action='永久對策', leader=Inspector(name='負責人'), d6_verified=True,
    )
    db_session.add(capa)
    db_session.flush()
    ncmr.related_capa_id = capa.id
    ncmr.related_capa_source = 'capa'
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)

    response = client.post(
        f'/api/capas/{capa.id}/close',
        json={'D8_confirmation': '完成'},
        headers={'Authorization': f'Bearer {token}'},
    )

    assert response.status_code == 200
    log = AuditLog.query.one()
    assert log.old_value['capa']['status'] == '進行中'
    assert log.new_value['capa']['status'] == '已結案'
    assert log.old_value['source'] == {
        'module': 'NCMR', 'id': ncmr.id, 'status': '矯正中',
        'related_capa_id': capa.id, 'related_capa_source': 'capa', 'deleted_at': None,
    }
    assert log.new_value['source']['status'] == '矯正完成'
    assert 'NCMR-SOURCE-SECRET' not in json.dumps(
        {'old': log.old_value, 'new': log.new_value}, ensure_ascii=False
    )


def test_capa_delete_audit_contains_complaint_unlink_without_secret(
    client, db_session
):
    """CAPA 刪除稽核需證明客訴回復與清除關聯。"""
    user = User(username='capa_complaint_snapshot', password='pw', role='admin', is_active=True)
    complaint = CustomerComplaint(
        complaint_no='CC-CAPA-SNAPSHOT', customer='客戶',
        complaint_date=datetime.date(2026, 8, 1),
        description='secret=COMPLAINT-SOURCE-SECRET', complaint_type='quality',
        status='處理中',
    )
    db_session.add_all([user, complaint])
    db_session.flush()
    capa = CorrectiveAction(
        eight_d_number='CAPA-COMPLAINT-SNAPSHOT', source_type='complaint',
        source_id=complaint.id, status='進行中',
    )
    db_session.add(capa)
    db_session.flush()
    complaint.related_capa_id = capa.id
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)

    response = client.delete(
        f'/api/capas/{capa.id}', json={'reason': '重複開立'},
        headers={'Authorization': f'Bearer {token}'},
    )

    assert response.status_code == 200
    log = AuditLog.query.one()
    assert log.old_value['source']['status'] == '處理中'
    assert log.old_value['source']['related_capa_id'] == capa.id
    assert log.new_value['source']['status'] == '待處理'
    assert log.new_value['source']['related_capa_id'] is None
    assert 'COMPLAINT-SOURCE-SECRET' not in json.dumps(
        {'old': log.old_value, 'new': log.new_value}, ensure_ascii=False
    )


def test_capa_list_serializes_both_sources_with_bounded_query_count(app, db_session):
    """清單序列化：NCMR／客訴兩種來源都要帶出廠商與不良描述，
    且查詢次數不得隨筆數線性成長（避免退回 N+1）。"""
    from sqlalchemy import event

    from backend.extensions import db
    from backend.models import Inspector

    leaders = [Inspector(name=f'負責人{i}') for i in range(6)]
    db_session.add_all(leaders)
    db_session.flush()

    for i in range(3):
        ncmr = NCMR(
            ncmr_number=f'NCMR-209902-{i:03d}', date=datetime.date(2099, 2, 1),
            source='巡檢', vendor=f'廠商{i}', description=f'NCMR不良{i}', status='待處理',
        )
        db_session.add(ncmr)
        db_session.flush()
        db_session.add(CorrectiveAction(
            eight_d_number=f'CAPA-N-209902-{i:03d}', source_type='ncmr',
            source_id=ncmr.id, ncmr_id=ncmr.id, status='進行中',
            d1_leader_id=leaders[i].id,
        ))

    for i in range(3):
        complaint = CustomerComplaint(
            complaint_no=f'CC-209902-{i:03d}', customer=f'客戶{i}',
            complaint_date=datetime.date(2099, 2, 1), description=f'客訴不良{i}',
            complaint_type='quality', status='處理中',
        )
        db_session.add(complaint)
        db_session.flush()
        db_session.add(CorrectiveAction(
            eight_d_number=f'CAPA-C-209902-{i:03d}', source_type='complaint',
            source_id=complaint.id, status='進行中',
            d1_leader_id=leaders[3 + i].id,
        ))
    db_session.commit()
    db_session.expire_all()
    db_session.expunge_all()

    statements = []

    def _record(conn, cursor, statement, params, context, executemany):
        statements.append(statement)

    event.listen(db.engine, 'before_cursor_execute', _record)
    try:
        result = CAPAService.list_capas(per_page=20)
    finally:
        event.remove(db.engine, 'before_cursor_execute', _record)

    rows = {row['no']: row for row in result['data']}
    assert rows['CAPA-N-209902-000']['vendor'] == '廠商0'
    assert rows['CAPA-N-209902-000']['ncmr_description'] == 'NCMR不良0'
    assert rows['CAPA-N-209902-000']['owner'] == '負責人0'
    assert rows['CAPA-C-209902-002']['vendor'] == '客戶2'          # 客訴以客戶名稱對應廠商欄
    assert rows['CAPA-C-209902-002']['ncmr_description'] == '客訴不良2'
    assert rows['CAPA-C-209902-002']['owner'] == '負責人5'

    # count + 主查詢(含 joinedload) + NCMR 批次 + 客訴批次 = 4；放寬到 6 留餘裕，
    # 但遠低於「每列各查一次」的 14 次。
    assert len(statements) <= 6, f'查詢次數 {len(statements)} 過多，可能又退回 N+1：{statements}'


# ── 簡化5D 流程缺口：永久對策、負責人、嚴格度 ──────────────────────

def _simplified_capa(**overrides):
    values = dict(
        eight_d_number='CAPA-5D-GAP',
        status='進行中',
        rigor='簡化5D',
        d2_what='問題',
        d3_action='暫時對策',
        d4_root_cause='真因',
        d6_verified=True,
        d6_result='追蹤 3 批無異常',
        d6_implement_date=datetime.date(2026, 11, 20),
    )
    values.update(overrides)
    return CorrectiveAction(**values)


def test_simplified_progress_counts_permanent_action_step(app, db_session):
    """簡化5D 的進度需包含 D5 永久對策（D2/D3/D4/D5/D6/D8 共 6 步）。"""
    capa = _simplified_capa()
    db_session.add(capa)
    db_session.commit()

    progress = CAPAService._calc_progress(capa)
    assert progress['total_steps'] == 6
    assert progress['completed_steps'] == 4   # D2、D3、D4、D6；D5 與 D8 未完成


def test_simplified_close_requires_permanent_action_and_owner(app, db_session):
    """簡化5D 缺永久對策或負責人時不可結案。"""
    capa = _simplified_capa()
    db_session.add(capa)
    db_session.commit()

    assert CAPAService.get_missing_step_labels(capa.id) == ['負責人', 'D5 永久對策']
    with pytest.raises(Exception, match='負責人、D5 永久對策'):
        CAPAService.close(capa.id, '確認結案', actor_id=None)

    capa.d5_action = '永久對策'
    capa.leader = Inspector(name='負責人')
    db_session.commit()
    assert CAPAService.get_missing_step_labels(capa.id) == []


def test_full_8d_close_gate_does_not_add_separate_owner_item(app, db_session):
    """完整8D 的負責人已由 D1 檢查涵蓋，不另列「負責人」。"""
    capa = _simplified_capa(eight_d_number='CAPA-8D-GAP', rigor='完整8D')
    db_session.add(capa)
    db_session.commit()

    labels = CAPAService.get_missing_step_labels(capa.id)
    assert '負責人' not in labels
    assert 'D1 成立團隊' in labels


def test_update_step_rejects_unknown_rigor(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-RIGOR-BAD')
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match='嚴格度'):
        CAPAService.update_step(capa.id, {'rigor': '簡化3D'})


def test_d3_not_required_counts_as_done_and_serializes(app, db_session):
    """勾選「不需暫時對策」即視為 D3 完成。"""
    capa = _simplified_capa(eight_d_number='CAPA-D3-NOT-REQUIRED', d3_action=None)
    db_session.add(capa)
    db_session.commit()
    assert CAPAService._calc_progress(capa)['step_status']['3'] is False

    result = CAPAService.update_step(capa.id, {'D3_not_required': True})

    assert result['D3_not_required'] is True
    assert result['progress']['step_status']['3'] is True


# ── 完成判定：預填不算完成、D7 需明確選擇 ──────────────────────────

def test_prefilled_d0_d2_count_as_done_only_after_user_saves(app, db_session):
    """建立時從來源預填的 D0／D2 不算完成，使用者儲存該步驟後才算。"""
    ncmr = NCMR(ncmr_number='NCMR-PREFILL', source='進料', description='外徑超差',
                vendor='測試廠商', quantity=10, defect_quantity=2, status='待處理')
    db_session.add(ncmr)
    db_session.commit()

    created = CAPAService.create_from_source('ncmr', ncmr.id, severity='Major')
    assert created['D0_symptom'] == '外徑超差'
    assert created['D2_who'] == '測試廠商'           # 其餘 5W2H 仍會預填
    status = created['progress']['step_status']
    assert status['0'] is False and status['2'] is False

    result = CAPAService.update_step(created['id'], {'step': 'D2', 'D2_where': '進料'})
    assert result['progress']['step_status']['2'] is True
    assert result['progress']['step_status']['0'] is False

    result = CAPAService.update_step(created['id'], {'step': 'D0', 'D0_symptom': '外徑超差'})
    assert result['progress']['step_status']['0'] is True


def test_d7_done_requires_checked_item_or_explicit_not_required(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-D7-DONE', rigor='完整8D')
    db_session.add(capa)
    db_session.commit()

    unchecked = [{'type': 'sop', 'checked': False}]
    result = CAPAService.update_step(capa.id, {'D7_actions': unchecked})
    assert result['progress']['step_status']['7'] is False

    result = CAPAService.update_step(capa.id, {'D7_actions': unchecked, 'D7_not_required': True})
    assert result['D7_not_required'] is True
    assert result['progress']['step_status']['7'] is True


def test_d7_not_required_conflicts_with_checked_items(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-D7-CONFLICT', rigor='完整8D')
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match='無需橫展'):
        CAPAService.update_step(capa.id, {
            'D7_actions': [{'type': 'sop', 'checked': True}],
            'D7_not_required': True,
        })


# ── 完整 8D：發生原因／流出原因、緊急應對措施 ─────────────────────────

def _new_full_capa(**overrides):
    """新規則下的完整 8D 單據（已確認步驟不為 NULL）。"""
    return _simplified_capa(rigor='完整8D', confirmed_steps=[], **overrides)


def test_new_full_8d_requires_escape_cause_and_action(app, db_session):
    capa = _new_full_capa(eight_d_number='CAPA-ESCAPE', d5_action='縮短換刀週期')
    db_session.add(capa)
    db_session.commit()
    status = CAPAService._calc_progress(capa)['step_status']
    assert status['4'] is False and status['5'] is False   # 只有發生原因與其對策

    result = CAPAService.update_step(capa.id, {
        'D4_escape_cause': '首件檢驗未量測外徑',
        'D5_escape_action': '首件檢驗表加入外徑量測',
    })
    assert result['D4_escape_cause'] == '首件檢驗未量測外徑'
    assert result['D5_escape_action'] == '首件檢驗表加入外徑量測'
    assert result['progress']['step_status']['4'] is True
    assert result['progress']['step_status']['5'] is True


def test_legacy_full_8d_and_simplified_do_not_require_escape_cause(app, db_session):
    legacy = _simplified_capa(eight_d_number='CAPA-LEGACY-8D', rigor='完整8D', d5_action='對策')
    simplified = _simplified_capa(eight_d_number='CAPA-NEW-5D', confirmed_steps=[], d5_action='對策')
    db_session.add_all([legacy, simplified])
    db_session.commit()

    for capa in (legacy, simplified):
        status = CAPAService._calc_progress(capa)['step_status']
        assert status['4'] is True and status['5'] is True


def test_d0_emergency_action_is_saved(app, db_session):
    capa = _new_full_capa(eight_d_number='CAPA-ERA')
    db_session.add(capa)
    db_session.commit()

    result = CAPAService.update_step(capa.id, {'step': 'D0', 'D0_emergency_action': '通知客戶並停止出貨'})

    assert result['D0_emergency_action'] == '通知客戶並停止出貨'


# ── D0 症狀與 D2 What 去重 ────────────────────────────────────────────

def test_full_8d_does_not_duplicate_symptom_into_d2_what(app, db_session):
    """完整 8D 的來源描述只帶入 D0 症狀；D2 What 留空時沿用 D0 症狀即算完成。"""
    ncmr = NCMR(ncmr_number='NCMR-DEDUP', source='進料', description='外徑超差',
                vendor='測試廠商', quantity=10, defect_quantity=2, status='待處理')
    db_session.add(ncmr)
    db_session.commit()

    created = CAPAService.create_from_source('ncmr', ncmr.id, severity='Major')

    assert created['D0_symptom'] == '外徑超差'
    assert created['D2_what'] is None
    result = CAPAService.update_step(created['id'], {'step': 'D2'})
    assert result['progress']['step_status']['2'] is True


def test_simplified_still_prefills_d2_what_and_requires_it(app, db_session):
    """簡化流程沒有 D0 分頁，問題描述仍由 D2 What 承載。"""
    ncmr = NCMR(ncmr_number='NCMR-DEDUP-5D', source='進料', description='刮傷',
                vendor='測試廠商', quantity=10, defect_quantity=1, status='待處理')
    db_session.add(ncmr)
    db_session.commit()

    created = CAPAService.create_from_source('ncmr', ncmr.id, severity='Minor')
    assert created['D2_what'] == '刮傷'

    result = CAPAService.update_step(created['id'], {'step': 'D2', 'D2_what': ''})
    assert result['progress']['step_status']['2'] is False


# ── D3 圍堵數量表、D6 暫時對策解除 ─────────────────────────────────────

def test_d3_containment_rows_are_cleaned_and_saved(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-CONTAIN')
    db_session.add(capa)
    db_session.commit()

    result = CAPAService.update_step(capa.id, {'D3_containment': [
        {'location': ' 廠內庫存 ', 'suspect_qty': '600', 'inspected_qty': 600, 'ng_qty': 60, 'disposition': '隔離重工'},
        {'location': '在途', 'suspect_qty': None, 'inspected_qty': '', 'ng_qty': None, 'disposition': ''},
    ]})

    assert result['D3_containment'] == [
        {'location': '廠內庫存', 'suspect_qty': 600, 'inspected_qty': 600, 'ng_qty': 60, 'disposition': '隔離重工'},
    ]


@pytest.mark.parametrize('row, message', [
    ({'location': '', 'inspected_qty': 5}, '地點'),
    ({'location': '客戶端', 'inspected_qty': -1}, '非負整數'),
    ({'location': '客戶端', 'inspected_qty': 'abc'}, '非負整數'),
    ({'location': '客戶端', 'inspected_qty': 10, 'ng_qty': 11}, '不良數量'),
    ({'location': '客戶端', 'suspect_qty': 10, 'inspected_qty': 11}, '已檢數量'),
])
def test_d3_containment_rejects_invalid_rows(app, db_session, row, message):
    capa = _simplified_capa(eight_d_number='CAPA-CONTAIN-BAD')
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match=message):
        CAPAService.update_step(capa.id, {'D3_containment': [row]})


def test_new_full_8d_d6_requires_interim_action_disposition(app, db_session):
    capa = _new_full_capa(eight_d_number='CAPA-ICA', d3_action='出貨前全檢',
                          d4_escape_cause='流出', d5_action='對策', d5_escape_action='流出對策')
    db_session.add(capa)
    db_session.commit()

    assert CAPAService._calc_progress(capa)['step_status']['6'] is False
    assert '暫時對策解除' in CAPAService.get_missing_step_labels(capa.id)

    # 選「已解除」但沒有日期仍未完成
    result = CAPAService.update_step(capa.id, {'D6_ica_status': '已解除'})
    assert result['progress']['step_status']['6'] is False

    result = CAPAService.update_step(capa.id, {'D6_ica_removed_date': '2026-12-01'})
    assert result['D6_ica_removed_date'] == '2026-12-01'
    assert result['progress']['step_status']['6'] is True
    assert '暫時對策解除' not in CAPAService.get_missing_step_labels(capa.id)

    result = CAPAService.update_step(capa.id, {'D6_ica_status': '持續保留', 'D6_ica_keep_reason': ''})
    assert result['progress']['step_status']['6'] is False
    result = CAPAService.update_step(capa.id, {'D6_ica_keep_reason': '客戶要求持續全檢三個月'})
    assert result['progress']['step_status']['6'] is True


def test_ica_disposition_not_required_without_interim_action_or_for_simplified(app, db_session):
    no_interim = _new_full_capa(eight_d_number='CAPA-NO-ICA', d3_action=None, d3_not_required=True)
    simplified = _simplified_capa(eight_d_number='CAPA-5D-ICA', confirmed_steps=[])
    legacy = _simplified_capa(eight_d_number='CAPA-LEGACY-ICA', rigor='完整8D')
    db_session.add_all([no_interim, simplified, legacy])
    db_session.commit()

    for capa in (no_interim, simplified, legacy):
        assert CAPAService._calc_progress(capa)['step_status']['6'] is True
        assert '暫時對策解除' not in CAPAService.get_missing_step_labels(capa.id)


def test_ica_status_rejects_unknown_value(app, db_session):
    capa = _new_full_capa(eight_d_number='CAPA-ICA-BAD')
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match='暫時對策處置無效'):
        CAPAService.update_step(capa.id, {'D6_ica_status': '不知道'})


# ── D6 驗證通過須先填驗證結果（完整 8D 另須實施日期）─────────────────────

def test_d6_verified_requires_result(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-D6-RESULT', confirmed_steps=[],
                            d6_verified=False, d6_result=None, d6_implement_date=None)
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match='驗證結果'):
        CAPAService.update_step(capa.id, {'step': 'D6', 'D6_verified': True, 'D6_result': '  '})
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).d6_verified is False

    # 簡化流程不要求實施日期
    result = CAPAService.update_step(capa.id, {'step': 'D6', 'D6_verified': True, 'D6_result': '抽驗 3 批無異常'})
    assert result['D6_verified'] is True
    assert result['progress']['step_status']['6'] is True


def test_new_full_8d_d6_verified_also_requires_implement_date(app, db_session):
    capa = _new_full_capa(eight_d_number='CAPA-D6-DATE', d3_not_required=True,
                          d6_verified=False, d6_result=None, d6_implement_date=None)
    db_session.add(capa)
    db_session.commit()

    with pytest.raises(ValueError, match='實施日期'):
        CAPAService.update_step(capa.id, {'step': 'D6', 'D6_verified': True, 'D6_result': '量測 30 支皆合格'})

    result = CAPAService.update_step(capa.id, {
        'step': 'D6', 'D6_verified': True, 'D6_result': '量測 30 支皆合格',
        'D6_implement_date': '2026-12-10',
    })
    assert result['progress']['step_status']['6'] is True


def test_d6_can_be_unchecked_without_result(app, db_session):
    capa = _simplified_capa(eight_d_number='CAPA-D6-UNCHECK', confirmed_steps=[], d6_result=None)
    db_session.add(capa)
    db_session.commit()

    result = CAPAService.update_step(capa.id, {'step': 'D6', 'D6_verified': False, 'D6_result': ''})

    assert result['D6_verified'] is False


def test_legacy_d6_without_result_keeps_old_rule_until_d6_is_edited(app, db_session):
    legacy = _simplified_capa(eight_d_number='CAPA-D6-LEGACY', d6_result=None, d6_implement_date=None)
    db_session.add(legacy)
    db_session.commit()

    assert CAPAService._calc_progress(legacy)['step_status']['6'] is True
    assert CAPAService.check_d6_gate(legacy.id) is True
    # 儲存其他步驟不受影響
    CAPAService.update_step(legacy.id, {'D3_action': '改為全檢'})
    # 動到 D6 時須補齊驗證結果
    with pytest.raises(ValueError, match='驗證結果'):
        CAPAService.update_step(legacy.id, {'D6_implement_date': '2026-12-01'})


def test_close_blocked_when_new_capa_verified_without_result(client, db_session):
    user = User(username='capa_d6_gate', password='pw', role='admin', is_active=True)
    capa = _simplified_capa(eight_d_number='CAPA-D6-GATE', confirmed_steps=['D2'],
                            d5_action='永久對策', leader=Inspector(name='負責人'), d6_result=None)
    db_session.add_all([user, capa])
    db_session.commit()
    headers = {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}

    gate = client.get(f'/api/capas/{capa.id}/close-gate', headers=headers).get_json()
    assert gate['d6_passed'] is False
    assert gate['can_close'] is False

    response = client.post(f'/api/capas/{capa.id}/close', json={'D8_confirmation': '結案'}, headers=headers)
    assert response.status_code == 409
    assert 'D6' in response.get_json()['error']['message']


# ── 目標結案日依嚴重度帶入 ───────────────────────────────────────────

@pytest.mark.parametrize('severity, days', [('Critical', 14), ('Major', 30), ('Minor', 45)])
def test_create_sets_target_deadline_by_severity(app, db_session, severity, days):
    ncmr = NCMR(ncmr_number=f'NCMR-DL-{severity}', source='進料', description='外徑超差', status='待處理')
    db_session.add(ncmr)
    db_session.commit()

    created = CAPAService.create_from_source('ncmr', ncmr.id, severity=severity)

    expected = datetime.date.today() + datetime.timedelta(days=days)
    assert created['D0_deadline'] == expected.isoformat()


def _capa_opened_on(opened: datetime.date, **overrides):
    return _simplified_capa(
        created_at=datetime.datetime.combine(opened, datetime.time(9, 30)), **overrides,
    )


def test_severity_change_recomputes_auto_deadline(app, db_session):
    opened = datetime.date(2026, 12, 1)
    capa = _capa_opened_on(opened, eight_d_number='CAPA-DL-AUTO', d0_severity='Minor',
                           d0_deadline=opened + datetime.timedelta(days=45))
    db_session.add(capa)
    db_session.commit()

    result = CAPAService.update_step(capa.id, {'D0_severity': 'Critical'})

    assert result['D0_deadline'] == '2026-12-15'


def test_severity_change_fills_empty_deadline(app, db_session):
    capa = _capa_opened_on(datetime.date(2026, 12, 1), eight_d_number='CAPA-DL-EMPTY',
                           d0_severity=None, d0_deadline=None)
    db_session.add(capa)
    db_session.commit()

    result = CAPAService.update_step(capa.id, {'D0_severity': 'Major'})

    assert result['D0_deadline'] == '2026-12-31'


def test_severity_change_keeps_manual_or_explicit_deadline(app, db_session):
    manual = _capa_opened_on(datetime.date(2026, 12, 1), eight_d_number='CAPA-DL-MANUAL',
                             d0_severity='Minor', d0_deadline=datetime.date(2026, 12, 20))
    explicit = _capa_opened_on(datetime.date(2026, 12, 1), eight_d_number='CAPA-DL-EXPLICIT',
                               d0_severity='Minor', d0_deadline=datetime.date(2027, 1, 15))
    db_session.add_all([manual, explicit])
    db_session.commit()

    assert CAPAService.update_step(manual.id, {'D0_severity': 'Critical'})['D0_deadline'] == '2026-12-20'
    result = CAPAService.update_step(explicit.id, {'D0_severity': 'Critical', 'D0_deadline': '2027-01-05'})
    assert result['D0_deadline'] == '2027-01-05'
