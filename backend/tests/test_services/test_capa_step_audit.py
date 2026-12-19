"""CAPA 步驟修改稽核與異動歷程"""
import datetime

import pytest

from backend.models import AuditLog, CorrectiveAction, Inspector, Role, User
from backend.services.capa_service import CAPAService
from backend.utils import generate_token


def _headers(user):
    return {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}


@pytest.fixture
def admin(db_session):
    user = User(username='capa_audit_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def capa(db_session):
    ca = CorrectiveAction(eight_d_number='CAPA-AUDIT-001', status='進行中', rigor='完整8D',
                          confirmed_steps=[], d4_root_cause='刀具磨耗', d0_severity='Major')
    db_session.add(ca)
    db_session.commit()
    return ca


def test_step_save_records_only_changed_fields(client, db_session, admin, capa):
    response = client.patch(f'/api/capas/{capa.id}/step', headers=_headers(admin), json={
        'step': 'D4',
        'D4_root_cause': '換刀週期過長',
        'D4_escape_cause': '首件未量測外徑',
        'D4_tool': None,                 # 沒變的欄位不記
    })

    assert response.status_code == 200
    log = AuditLog.query.filter_by(module='CAPA', action='update').one()
    assert log.user_id == admin.id
    assert log.record_id == capa.id
    assert log.old_value == {'step': 'D4', 'fields': {'D4_root_cause': '刀具磨耗', 'D4_escape_cause': None}}
    assert log.new_value == {'step': 'D4', 'fields': {
        'D4_root_cause': '換刀週期過長', 'D4_escape_cause': '首件未量測外徑',
    }}


def test_save_without_changes_writes_no_audit(app, db_session, capa):
    CAPAService.update_step(capa.id, {'step': 'D4', 'D4_root_cause': '刀具磨耗', 'D4_escape_cause': ''})

    assert AuditLog.query.count() == 0


def test_failed_save_writes_no_audit(app, db_session, capa):
    with pytest.raises(ValueError):
        CAPAService.update_step(capa.id, {'step': 'D6', 'D6_verified': True})

    assert AuditLog.query.count() == 0


def test_json_field_change_is_detected(app, db_session, capa):
    CAPAService.update_step(capa.id, {'D3_containment': [
        {'location': '客戶端', 'inspected_qty': 40, 'ng_qty': 2},
    ]}, actor_id=None)

    log = AuditLog.query.one()
    assert log.old_value['fields'] == {'D3_containment': None}
    assert log.new_value['fields']['D3_containment'][0]['location'] == '客戶端'


def test_history_api_formats_changes(client, db_session, admin, capa):
    leader = Inspector(name='王小明')
    db_session.add(leader)
    db_session.commit()
    client.patch(f'/api/capas/{capa.id}/step', headers=_headers(admin), json={
        'step': 'D1', 'D1_leader_id': leader.id,
    })
    client.patch(f'/api/capas/{capa.id}/step', headers=_headers(admin), json={
        'step': 'D6', 'D6_result': '量測 30 支合格', 'D6_implement_date': '2026-12-10', 'D6_verified': True,
    })

    response = client.get(f'/api/capas/{capa.id}/history', headers=_headers(admin))

    assert response.status_code == 200
    latest, first = response.get_json()
    assert latest['action_label'] == '修改'
    assert latest['user'] == admin.username
    assert latest['step'] == 'D6 實施驗證'
    changes = {c['label']: (c['old'], c['new']) for c in latest['changes']}
    assert changes['D6 驗證通過'] == ('否', '是')
    assert changes['D6 實施日期'] == ('', '2026-12-10')
    assert changes['D6 驗證結果'] == ('', '量測 30 支合格')
    assert first['changes'] == [{'field': 'D1_leader_id', 'label': '負責人', 'old': '', 'new': '王小明'}]


def test_history_includes_close_and_reopen(client, db_session, admin):
    ca = CorrectiveAction(eight_d_number='CAPA-AUDIT-CLOSE', status='進行中', rigor='簡化5D',
                          d2_what='問題', d3_action='對策', d4_root_cause='真因', d5_action='永久對策',
                          leader=Inspector(name='負責人'), d6_verified=True)
    db_session.add(ca)
    db_session.commit()
    client.post(f'/api/capas/{ca.id}/close', json={'D8_confirmation': '追蹤 3 批無異常'}, headers=_headers(admin))
    client.post(f'/api/capas/{ca.id}/reopen', json={'reason': '客戶再發'}, headers=_headers(admin))

    history = client.get(f'/api/capas/{ca.id}/history', headers=_headers(admin)).get_json()

    assert [(h['action_label'], h['note']) for h in history] == [
        ('重新開啟', '客戶再發'),
        ('結案', None),
    ]


def test_history_requires_view_permission_and_existing_capa(client, db_session, admin, capa):
    db_session.add(Role(code='no_capa', name='無 CAPA', permissions={'ncmr.view': True}))
    user = User(username='no_capa_user', password='pw', role='no_capa', is_active=True)
    db_session.add(user)
    db_session.commit()

    assert client.get(f'/api/capas/{capa.id}/history', headers=_headers(user)).status_code == 403
    assert client.get('/api/capas/999999/history', headers=_headers(admin)).status_code == 404


def test_history_display_for_structured_fields(app, db_session, capa):
    from backend.services.capa_audit import capa_history

    CAPAService.update_step(capa.id, {
        'D4_tool': '5why',
        'D4_five_why': [{'why': '尺寸超差', 'answer': '刀具磨耗'}],
        'D7_actions': [{'type': 'sop', 'checked': True}, {'type': 'pfmea', 'checked': False}],
        'D0_deadline': datetime.date(2026, 12, 31).isoformat(),
    })

    changes = {c['field']: c['new'] for c in capa_history(capa.id)[0]['changes']}
    assert changes['D4_five_why'] == 'Why 1：尺寸超差 → 刀具磨耗'
    assert changes['D7_actions'] == 'SOP / WI 更新'
    assert changes['D0_deadline'] == '2026-12-31'


def test_history_step_label_for_simplified_basics(app, db_session, capa):
    from backend.services.capa_audit import capa_history

    CAPAService.update_step(capa.id, {'step': 'basics', 'D0_severity': 'Minor'})

    assert capa_history(capa.id)[0]['step'] == '基本資訊'
