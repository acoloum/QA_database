"""CAPA 已結案擋刪除與重新開啟"""
import datetime

import pytest

from backend.models import AuditLog, CorrectiveAction, CustomerComplaint, Inspector, NCMR, Role, User
from backend.utils import generate_token


def _headers(user):
    token = generate_token(user.id, user.username, user.role, user.token_version)
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture
def admin(db_session):
    user = User(username='capa_reopen_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


def _closable_capa(**overrides):
    """簡化 5D、各步驟已填妥、可直接結案的 CAPA。"""
    values = dict(
        eight_d_number='CAPA-REOPEN-001',
        status='進行中',
        rigor='簡化5D',
        d2_what='問題', d3_action='對策', d4_root_cause='真因', d5_action='永久對策',
        leader=Inspector(name='負責人'), d6_verified=True,
    )
    values.update(overrides)
    return CorrectiveAction(**values)


@pytest.fixture
def closed_ncmr_capa(client, db_session, admin):
    """由 NCMR 開立、已透過 API 結案的 CAPA（NCMR 因此變成「矯正完成」）。"""
    ncmr = NCMR(ncmr_number='NCMR-REOPEN-001', date=datetime.date(2026, 11, 1),
                source='進料', description='外徑超差', status='矯正中')
    db_session.add(ncmr)
    db_session.flush()
    capa = _closable_capa(source_type='ncmr', source_id=ncmr.id, ncmr_id=ncmr.id)
    db_session.add(capa)
    db_session.flush()
    ncmr.related_capa_id = capa.id
    ncmr.related_capa_source = 'capa'
    db_session.commit()
    response = client.post(f'/api/capas/{capa.id}/close',
                           json={'D8_confirmation': '追蹤 3 批無異常'}, headers=_headers(admin))
    assert response.status_code == 200
    return ncmr, capa


# ── 已結案擋刪除 ─────────────────────────────────────────────

def test_delete_closed_capa_is_rejected_and_keeps_source(client, db_session, admin, closed_ncmr_capa):
    ncmr, capa = closed_ncmr_capa

    response = client.delete(f'/api/capas/{capa.id}', json={'reason': '重複開立'}, headers=_headers(admin))

    assert response.status_code == 409
    body = response.get_json()
    assert body['error']['code'] == 'INVALID_STATE'
    assert '重新開啟' in body['error']['message']
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).deleted_at is None
    persisted_ncmr = db_session.get(NCMR, ncmr.id)
    assert persisted_ncmr.status == '矯正完成'
    assert persisted_ncmr.related_capa_id == capa.id
    assert AuditLog.query.filter_by(action='delete').count() == 0


# ── 重新開啟 ─────────────────────────────────────────────────

def test_reopen_clears_d8_and_reverts_ncmr(client, db_session, admin, closed_ncmr_capa):
    ncmr, capa = closed_ncmr_capa

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': '客戶端再次發生'}, headers=_headers(admin))

    assert response.status_code == 200
    body = response.get_json()
    assert body['status'] == '進行中'
    assert body['D8_confirmation'] is None
    assert body['D8_close_date'] is None
    assert body['closed_at'] is None
    # 其他步驟保留，只有 D8 回到未完成
    assert body['D6_verified'] is True
    assert body['progress']['step_status']['8'] is False
    assert body['reopen_history'][0]['reason'] == '客戶端再次發生'
    assert body['reopen_history'][0]['user'] == admin.username
    assert body['reopen_history'][0]['previous_close_date'] == datetime.date.today().isoformat()

    db_session.expire_all()
    assert db_session.get(NCMR, ncmr.id).status == '矯正中'
    log = AuditLog.query.filter_by(action='reopen').one()
    assert log.module == 'CAPA' and log.record_id == capa.id
    assert log.old_value['capa']['status'] == '已結案'
    assert log.old_value['d8_confirmation'] == '追蹤 3 批無異常'
    assert log.new_value['capa']['status'] == '進行中'
    assert log.new_value['source']['status'] == '矯正中'
    assert log.new_value['reason'] == '客戶端再次發生'


def test_reopened_capa_can_be_closed_again(client, db_session, admin, closed_ncmr_capa):
    ncmr, capa = closed_ncmr_capa
    client.post(f'/api/capas/{capa.id}/reopen', json={'reason': '補資料'}, headers=_headers(admin))

    response = client.post(f'/api/capas/{capa.id}/close',
                           json={'D8_confirmation': '再次確認'}, headers=_headers(admin))

    assert response.status_code == 200
    assert response.get_json()['status'] == '已結案'
    db_session.expire_all()
    assert db_session.get(NCMR, ncmr.id).status == '矯正完成'


def test_reopen_leaves_ncmr_closed_by_user_untouched(client, db_session, admin, closed_ncmr_capa):
    """NCMR 已由使用者另行結案，重開 CAPA 不改動 NCMR。"""
    ncmr, capa = closed_ncmr_capa
    ncmr.status = '已結案'
    db_session.commit()

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': '補資料'}, headers=_headers(admin))

    assert response.status_code == 200
    db_session.expire_all()
    assert db_session.get(NCMR, ncmr.id).status == '已結案'


def test_reopen_reverts_source_and_linked_complaints(client, db_session, admin):
    first = CustomerComplaint(complaint_no='CC-REOPEN-001', customer='客戶',
                              complaint_date=datetime.date(2026, 11, 1),
                              description='刮傷', complaint_type='quality', status='處理中')
    second = CustomerComplaint(complaint_no='CC-REOPEN-002', customer='客戶',
                               complaint_date=datetime.date(2026, 11, 2),
                               description='刮傷', complaint_type='quality', status='處理中')
    db_session.add_all([first, second])
    db_session.flush()
    capa = _closable_capa(eight_d_number='CAPA-REOPEN-C01',
                          source_type='complaint', source_id=first.id)
    db_session.add(capa)
    db_session.flush()
    first.related_capa_id = capa.id
    second.related_capa_id = capa.id
    db_session.commit()
    client.post(f'/api/capas/{capa.id}/close', json={'D8_confirmation': '結案'}, headers=_headers(admin))
    db_session.expire_all()
    assert db_session.get(CustomerComplaint, second.id).status == '已結案'

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': '再發'}, headers=_headers(admin))

    assert response.status_code == 200
    db_session.expire_all()
    for complaint_id in (first.id, second.id):
        persisted = db_session.get(CustomerComplaint, complaint_id)
        assert persisted.status == '處理中'
        assert persisted.related_capa_id == capa.id


@pytest.mark.parametrize('reason', ['', '   ', 'x' * 501])
def test_reopen_requires_valid_reason(client, db_session, admin, closed_ncmr_capa, reason):
    _ncmr, capa = closed_ncmr_capa

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': reason}, headers=_headers(admin))

    assert response.status_code == 400
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).status == '已結案'
    assert AuditLog.query.filter_by(action='reopen').count() == 0


def test_reopen_rejects_open_capa(client, db_session, admin):
    capa = _closable_capa(eight_d_number='CAPA-REOPEN-OPEN')
    db_session.add(capa)
    db_session.commit()

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': '測試'}, headers=_headers(admin))

    assert response.status_code == 409
    assert response.get_json()['error']['code'] == 'INVALID_STATE'


def test_reopen_missing_capa_returns_404(client, admin):
    response = client.post('/api/capas/999999/reopen',
                           json={'reason': '測試'}, headers=_headers(admin))

    assert response.status_code == 404


def test_reopen_requires_close_permission(client, db_session, closed_ncmr_capa):
    _ncmr, capa = closed_ncmr_capa
    db_session.add(Role(code='capa_editor_only', name='僅編輯',
                        permissions={'capa.view': True, 'capa.edit': True}))
    user = User(username='capa_editor_only_user', password='pw', role='capa_editor_only', is_active=True)
    db_session.add(user)
    db_session.commit()

    response = client.post(f'/api/capas/{capa.id}/reopen',
                           json={'reason': '測試'}, headers=_headers(user))

    assert response.status_code == 403
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).status == '已結案'
