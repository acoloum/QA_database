"""CAPA D8 效果確認：只帶入範本標題不算填寫"""
import pytest

from backend.models import CorrectiveAction, Inspector, User
from backend.services.capa_service import (
    EFFECTIVENESS_TEMPLATE, CAPAService, effectiveness_filled,
)
from backend.utils import generate_token


def _headers(user):
    return {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}


@pytest.fixture
def admin(db_session):
    user = User(username='capa_effect_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def capa(db_session):
    ca = CorrectiveAction(eight_d_number='CAPA-EFFECT-001', status='進行中', rigor='簡化5D',
                          d2_what='問題', d3_action='對策', d4_root_cause='真因', d5_action='永久對策',
                          leader=Inspector(name='負責人'), d6_verified=True)
    db_session.add(ca)
    db_session.commit()
    return ca


@pytest.mark.parametrize('text, expected', [
    (None, False),
    ('  \n ', False),
    (EFFECTIVENESS_TEMPLATE, False),
    ('追蹤期間：\n追蹤結果:', False),
    ('追蹤期間／批數：5 批\n追蹤結果：\n是否再發生：', True),
    ('追蹤三批無異常', True),
])
def test_effectiveness_filled(text, expected):
    assert effectiveness_filled(text) is expected


def test_close_rejects_template_only(client, db_session, admin, capa):
    response = client.post(f'/api/capas/{capa.id}/close',
                           json={'D8_confirmation': EFFECTIVENESS_TEMPLATE}, headers=_headers(admin))

    assert response.status_code == 400
    assert '效果確認' in response.get_json()['error']['message']
    db_session.refresh(capa)
    assert capa.status == '進行中'


def test_service_close_also_rejects_template_only(app, db_session, capa):
    with pytest.raises(ValueError, match='效果確認'):
        CAPAService.close(capa_id=capa.id, confirmation=EFFECTIVENESS_TEMPLATE,
                          recognition=None, actor_id=None)


def test_close_accepts_filled_template(client, db_session, admin, capa):
    text = '追蹤期間／批數：12/1～12/15 共 5 批\n追蹤結果：全數合格\n是否再發生：否'
    response = client.post(f'/api/capas/{capa.id}/close',
                           json={'D8_confirmation': text}, headers=_headers(admin))

    assert response.status_code == 200
    db_session.refresh(capa)
    assert capa.status == '已結案'


def test_progress_step8_needs_real_content(app, db_session, capa):
    CAPAService.update_step(capa.id, {'step': 'D8', 'D8_confirmation': EFFECTIVENESS_TEMPLATE})
    assert CAPAService.get_detail(capa.id)['progress']['step_status']['8'] is False

    CAPAService.update_step(capa.id, {'step': 'D8', 'D8_confirmation': '追蹤 3 批無異常'})
    assert CAPAService.get_detail(capa.id)['progress']['step_status']['8'] is True
