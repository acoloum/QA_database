"""CAPA 結案後效果追蹤：結案設定追蹤日、到期提醒、登錄結果、重新開啟清除"""
import datetime

import pytest

from backend.models import AuditLog, CorrectiveAction, Inspector, Role, User
from backend.services.capa_audit import capa_history
from backend.services.capa_service import CAPAService
from backend.utils import generate_token


def _headers(user):
    return {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}


def _iso(days):
    return (datetime.date.today() + datetime.timedelta(days=days)).isoformat()


@pytest.fixture
def admin(db_session):
    user = User(username='capa_follow_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


def _closable(no='CAPA-FOLLOW-001'):
    return CorrectiveAction(eight_d_number=no, status='進行中', rigor='簡化5D',
                            d2_what='問題', d3_action='對策', d4_root_cause='真因', d5_action='永久對策',
                            leader=Inspector(name=f'負責人-{no}'), d6_verified=True)


@pytest.fixture
def capa(db_session):
    ca = _closable()
    db_session.add(ca)
    db_session.commit()
    return ca


def _close(client, admin, ca, follow_up_due=None):
    body = {'D8_confirmation': '追蹤 3 批無異常'}
    if follow_up_due is not None:
        body['follow_up_due'] = follow_up_due
    return client.post(f'/api/capas/{ca.id}/close', json=body, headers=_headers(admin))


def test_close_sets_follow_up_due(client, db_session, admin, capa):
    response = _close(client, admin, capa, _iso(90))

    assert response.status_code == 200
    assert response.get_json()['follow_up']['due'] == _iso(90)
    log = AuditLog.query.filter_by(action='close').one()
    assert log.new_value['follow_up_due'] == _iso(90)
    assert capa_history(capa.id)[0]['note'] == f'效果追蹤日：{_iso(90)}'


def test_close_without_follow_up_is_allowed(client, db_session, admin, capa):
    response = _close(client, admin, capa, '')

    assert response.status_code == 200
    assert response.get_json()['follow_up']['due'] is None


@pytest.mark.parametrize('due, message', [
    (_iso(0), '晚於今天'),
    (_iso(-3), '晚於今天'),
    (_iso(731), '兩年'),
    ('2027/01/01', '日期格式錯誤'),
])
def test_close_rejects_invalid_follow_up_due(client, db_session, admin, capa, due, message):
    response = _close(client, admin, capa, due)

    assert response.status_code == 400
    assert message in response.get_json()['error']['message']
    db_session.refresh(capa)
    assert capa.status == '進行中'


def test_follow_ups_due_lists_only_pending_within_7_days(client, db_session, admin):
    rows = {}
    for no, due in (('DUE-SOON', 5), ('DUE-LATER', 30), ('DUE-DONE', 3), ('DUE-OVERDUE', 2)):
        ca = _closable(no)
        db_session.add(ca)
        db_session.commit()
        _close(client, admin, ca, _iso(due))
        rows[no] = ca
    # 已登錄的不再提醒；逾期的仍列出（直接改日期模擬時間經過）
    client.post(f"/api/capas/{rows['DUE-DONE'].id}/follow-up", headers=_headers(admin),
                json={'verdict': '有效', 'result': '三個月無再發'})
    rows['DUE-OVERDUE'].follow_up_due = datetime.date.today() - datetime.timedelta(days=4)
    db_session.commit()

    data = client.get('/api/capas/follow-ups-due', headers=_headers(admin)).get_json()

    assert [(d['no'], d['days_to_follow_up']) for d in data] == [('DUE-OVERDUE', -4), ('DUE-SOON', 5)]


def test_record_follow_up(client, db_session, admin, capa):
    _close(client, admin, capa, _iso(90))

    response = client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                           json={'verdict': '再發生', 'result': '12 月客戶端再發 2 支'})

    assert response.status_code == 200
    follow = response.get_json()['follow_up']
    assert follow == {
        'due': _iso(90), 'verdict': '再發生', 'result': '12 月客戶端再發 2 支',
        'done_date': datetime.date.today().isoformat(), 'by': admin.username,
    }
    entry = capa_history(capa.id)[0]
    assert (entry['action_label'], entry['note']) == ('效果追蹤', '再發生：12 月客戶端再發 2 支')

    again = client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                        json={'verdict': '有效', 'result': '改判'})
    assert again.status_code == 409


@pytest.mark.parametrize('body, message', [
    ({'verdict': '還好', 'result': 'x'}, '追蹤判定'),
    ({'verdict': '有效', 'result': '  '}, '請填寫追蹤結果'),
    ({'verdict': '有效', 'result': 'x' * 1001}, '不可超過'),
])
def test_record_follow_up_validation(client, db_session, admin, capa, body, message):
    _close(client, admin, capa, _iso(90))

    response = client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin), json=body)

    assert response.status_code == 400
    assert message in response.get_json()['error']['message']


def test_record_follow_up_requires_pending_follow_up(client, db_session, admin, capa):
    # 進行中
    assert client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                       json={'verdict': '有效', 'result': 'x'}).status_code == 409
    # 結案但未設定追蹤日
    _close(client, admin, capa)
    assert client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                       json={'verdict': '有效', 'result': 'x'}).status_code == 409


def test_record_follow_up_requires_close_permission(client, db_session, admin, capa):
    _close(client, admin, capa, _iso(90))
    db_session.add(Role(code='capa_only_edit', name='CAPA 編輯',
                        permissions={'capa.view': True, 'capa.edit': True}))
    editor = User(username='capa_follow_editor', password='pw', role='capa_only_edit', is_active=True)
    db_session.add(editor)
    db_session.commit()

    response = client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(editor),
                           json={'verdict': '有效', 'result': 'x'})

    assert response.status_code == 403


def test_reopen_clears_follow_up_and_keeps_history(client, db_session, admin, capa):
    _close(client, admin, capa, _iso(90))
    client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                json={'verdict': '再發生', 'result': '客戶端再發'})

    response = client.post(f'/api/capas/{capa.id}/reopen', headers=_headers(admin), json={'reason': '追蹤發現再發'})

    assert response.status_code == 200
    assert response.get_json()['follow_up'] == {
        'due': None, 'verdict': None, 'result': None, 'done_date': None, 'by': None,
    }
    reopen_log = AuditLog.query.filter_by(action='reopen').one()
    assert reopen_log.old_value['follow_up']['verdict'] == '再發生'
    assert [h['action_label'] for h in capa_history(capa.id)] == ['重新開啟', '效果追蹤', '結案']


def test_report_and_list_include_follow_up(client, db_session, admin, capa):
    from backend.services.eightd_sections import build_d_sections

    _close(client, admin, capa, _iso(90))
    client.post(f'/api/capas/{capa.id}/follow-up', headers=_headers(admin),
                json={'verdict': '有效', 'result': '三個月無再發'})

    d8 = next(s for s in build_d_sections(CAPAService.get_detail(capa.id)) if s.title == 'D8 結案確認')
    labels = dict(d8.rows)
    assert labels['效果追蹤日'] == _iso(90)
    assert labels['追蹤結果'].startswith('有效（')
    item = CAPAService.list_capas(page=1, per_page=10)['data'][0]
    assert (item['follow_up_due'], item['follow_up_verdict'], item['days_to_follow_up']) == (_iso(90), '有效', None)
