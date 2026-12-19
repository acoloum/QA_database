"""CAPA 多人同時編輯保護：各分頁內容指紋，分頁已被他人修改時拒絕儲存"""
import pytest

from backend.models import CorrectiveAction, Inspector, User
from backend.services.capa_concurrency import SECTION_FIELDS
from backend.utils import generate_token


def _headers(user):
    token = generate_token(user.id, user.username, user.role, user.token_version)
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture
def users(db_session):
    a = User(username='編輯者甲', password='pw', role='admin', is_active=True)
    b = User(username='編輯者乙', password='pw', role='admin', is_active=True)
    db_session.add_all([a, b])
    db_session.commit()
    return a, b


@pytest.fixture
def capa(db_session):
    ca = CorrectiveAction(eight_d_number='CAPA-CONC-001', status='進行中', rigor='完整8D',
                          confirmed_steps=[], d2_what='外徑超差', d3_action='全檢')
    db_session.add(ca)
    db_session.commit()
    return ca


def _versions(client, user, capa_id):
    response = client.get(f'/api/capas/{capa_id}', headers=_headers(user))
    assert response.status_code == 200
    return response.get_json()['section_versions']


def _save(client, user, capa_id, payload):
    return client.patch(f'/api/capas/{capa_id}/step', json=payload, headers=_headers(user))


def test_detail_has_version_for_every_section(client, users, capa):
    versions = _versions(client, users[0], capa.id)

    assert set(versions) == set(SECTION_FIELDS)
    assert all(isinstance(v, str) and v for v in versions.values())


def test_save_with_current_version_updates_only_that_section(client, users, capa):
    a, _ = users
    before = _versions(client, a, capa.id)

    response = _save(client, a, capa.id, {'step': 'D2', 'base_version': before['D2'], 'D2_what': '內徑超差'})

    assert response.status_code == 200
    after = response.get_json()['section_versions']
    assert after['D2'] != before['D2']
    assert after['D3'] == before['D3']
    # 回傳的指紋可直接用於下一次儲存（同一人連續儲存不會被自己擋下）
    again = _save(client, a, capa.id, {'step': 'D2', 'base_version': after['D2'], 'D2_what': '真圓度超差'})
    assert again.status_code == 200


def test_stale_version_is_rejected_with_last_editor(client, db_session, users, capa):
    a, b = users
    loaded = _versions(client, a, capa.id)
    assert _save(client, b, capa.id, {'step': 'D2', 'base_version': loaded['D2'], 'D2_what': '乙的描述'}).status_code == 200

    response = _save(client, a, capa.id, {'step': 'D2', 'base_version': loaded['D2'], 'D2_what': '甲的描述'})

    assert response.status_code == 409
    error = response.get_json()['error']
    assert error['code'] == 'CONFLICT'
    assert '「D2 問題描述」已被編輯者乙' in error['message']
    assert error['details']['section'] == 'D2'
    assert error['details']['last_editor'] == '編輯者乙'
    db_session.expire_all()
    assert db_session.get(CorrectiveAction, capa.id).d2_what == '乙的描述'

    # 改用最新指紋後即可儲存
    retry = _save(client, a, capa.id, {
        'step': 'D2', 'base_version': error['details']['current_version'], 'D2_what': '甲的描述',
    })
    assert retry.status_code == 200


def test_other_section_change_does_not_block(client, users, capa):
    a, b = users
    loaded = _versions(client, a, capa.id)
    assert _save(client, b, capa.id, {'step': 'D3', 'base_version': loaded['D3'], 'D3_action': '隔離'}).status_code == 200

    response = _save(client, a, capa.id, {'step': 'D2', 'base_version': loaded['D2'], 'D2_what': '甲的描述'})

    assert response.status_code == 200


def test_basics_conflicts_with_leader_change_in_d1(client, db_session, users, capa):
    a, b = users
    leader = Inspector(name='王小明')
    db_session.add(leader)
    db_session.commit()
    loaded = _versions(client, a, capa.id)
    assert _save(client, b, capa.id, {
        'step': 'D1', 'base_version': loaded['D1'], 'D1_leader_id': leader.id,
    }).status_code == 200

    response = _save(client, a, capa.id, {
        'step': 'basics', 'base_version': loaded['basics'], 'D0_severity': 'Minor', 'rigor': '簡化5D',
    })

    assert response.status_code == 409
    assert '「基本資訊」' in response.get_json()['error']['message']


def test_save_without_version_still_works(client, users, capa):
    response = _save(client, users[0], capa.id, {'step': 'D2', 'D2_what': '不帶指紋'})

    assert response.status_code == 200


def test_non_string_version_is_rejected(client, users, capa):
    response = _save(client, users[0], capa.id, {'step': 'D2', 'base_version': 123, 'D2_what': 'x'})

    assert response.status_code == 400
    assert 'base_version' in response.get_json()['error']['message']
