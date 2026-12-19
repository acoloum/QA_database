"""CAPA 刪除：原因必填、進行中橫展任務擋刪除；D7 取消勾選訊息"""
import pytest

from backend.models import ActionTask, AuditLog, CorrectiveAction, User
from backend.services.capa_service import CAPAService
from backend.utils import generate_token


def _headers(user):
    token = generate_token(user.id, user.username, user.role, user.token_version)
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture
def admin(db_session):
    user = User(username='capa_delete_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def capa(db_session):
    ca = CorrectiveAction(eight_d_number='CAPA-DEL-001', status='進行中', rigor='完整8D')
    db_session.add(ca)
    db_session.commit()
    return ca


def _task(capa_id, category, status, no):
    return ActionTask(
        task_no=no, source_type='capa', source_id=capa_id,
        category=category, title=f'{category} 任務', status=status,
    )


@pytest.mark.parametrize('body, message', [
    (None, '請填寫刪除原因'),
    ({'reason': '   '}, '請填寫刪除原因'),
    ({'reason': 123}, '請填寫刪除原因'),
    ({'reason': '字' * 501}, '不可超過 500 字'),
])
def test_delete_requires_reason(client, db_session, admin, capa, body, message):
    response = client.delete(f'/api/capas/{capa.id}', json=body, headers=_headers(admin))

    assert response.status_code == 400
    assert message in response.get_json()['error']['message']
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).deleted_at is None


def test_delete_blocked_by_in_progress_task(client, db_session, admin, capa):
    db_session.add(_task(capa.id, 'pfmea', 'in_progress', 'TASK-DEL-1'))
    db_session.commit()

    response = client.delete(f'/api/capas/{capa.id}', json={'reason': '重複開立'}, headers=_headers(admin))

    assert response.status_code == 409
    error = response.get_json()['error']
    assert error['code'] == 'INVALID_STATE'
    assert '「pfmea 任務」正在進行中' in error['message']
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).deleted_at is None
    assert ActionTask.query.filter_by(source_id=capa.id).count() == 1


def test_delete_records_reason_and_removes_pending_tasks(client, db_session, admin, capa):
    db_session.add_all([
        _task(capa.id, 'pfmea', 'pending', 'TASK-DEL-2'),
        _task(capa.id, 'sop', 'completed', 'TASK-DEL-3'),
    ])
    db_session.commit()

    response = client.delete(f'/api/capas/{capa.id}', json={'reason': ' 重複開立 '}, headers=_headers(admin))

    assert response.status_code == 200
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).deleted_at is not None
    remaining = ActionTask.query.filter_by(source_type='capa', source_id=capa.id).all()
    assert [t.status for t in remaining] == ['completed']
    log = AuditLog.query.filter_by(module='CAPA', action='delete').one()
    assert log.new_value['reason'] == '重複開立'


@pytest.mark.parametrize('status, label', [('completed', '已完成'), ('waived', '已豁免')])
def test_uncheck_finished_d7_task_message_is_chinese(app, db_session, capa, status, label):
    capa.d7_actions = [{'type': 'pfmea', 'checked': True}]
    db_session.add(_task(capa.id, 'pfmea', status, f'TASK-D7-{status}'))
    db_session.commit()

    with pytest.raises(ValueError, match=f'「pfmea 任務」{label}，不可取消勾選'):
        CAPAService.update_step(capa.id, {'D7_actions': [{'type': 'pfmea', 'checked': False}]})
