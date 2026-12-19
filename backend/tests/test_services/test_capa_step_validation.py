"""CAPA 步驟儲存的欄位檢查：嚴重度選項、人員是否存在、清單格式"""
import pytest

from backend.models import AuditLog, CorrectiveAction, Inspector, Role, User
from backend.services.capa_service import CAPAService
from backend.utils import generate_token


@pytest.fixture
def people(db_session):
    a, b = Inspector(name='王小明'), Inspector(name='陳大華')
    db_session.add_all([a, b])
    db_session.commit()
    return a, b


@pytest.fixture
def capa(db_session):
    ca = CorrectiveAction(eight_d_number='CAPA-VALID-001', status='進行中', rigor='完整8D',
                          confirmed_steps=[], d0_severity='Major', d4_root_cause='刀具磨耗')
    db_session.add(ca)
    db_session.commit()
    return ca


@pytest.mark.parametrize('payload, message', [
    ({'D0_severity': 'Urgent'}, '嚴重度無效'),
    ({'D0_criteria': '外徑超差'}, '判斷準則格式錯誤'),
    ({'D0_criteria': ['a'] * 21}, '判斷準則最多'),
    ({'D1_leader_id': '5'}, '負責人格式錯誤'),
    ({'D1_champion_id': True}, 'Champion格式錯誤'),
    ({'D1_members': [1, 'x']}, '團隊成員格式錯誤'),
    ({'D1_members': 3}, '團隊成員格式錯誤'),
])
def test_rejects_malformed_values(app, db_session, capa, payload, message):
    with pytest.raises(ValueError, match=message):
        CAPAService.update_step(capa.id, {'step': 'D1', 'D4_root_cause': '改了', **payload})
    db_session.refresh(capa)
    assert capa.d4_root_cause == '刀具磨耗'   # 整筆拒絕，其他欄位也未寫入
    assert capa.d0_severity == 'Major'


def test_rejects_unknown_people(app, db_session, capa, people):
    a, _ = people
    with pytest.raises(ValueError, match=r'負責人不存在（人員代號 99999）'):
        CAPAService.update_step(capa.id, {'D1_leader_id': 99999, 'D1_champion_id': a.id})
    with pytest.raises(ValueError, match=r'團隊成員不存在（人員代號 88888、99999）'):
        CAPAService.update_step(capa.id, {'D1_members': [a.id, 88888, 99999]})
    db_session.refresh(capa)
    assert capa.d1_leader_id is None and capa.d1_champion_id is None and not capa.d1_members


def test_accepts_valid_people_and_normalizes(app, db_session, capa, people):
    a, b = people
    CAPAService.update_step(capa.id, {
        'step': 'D1', 'D1_leader_id': a.id, 'D1_champion_id': b.id, 'D1_members': [b.id, a.id, b.id],
    })
    db_session.refresh(capa)
    assert (capa.d1_leader_id, capa.d1_champion_id, capa.d1_members) == (a.id, b.id, [b.id, a.id])

    # 空字串視為清空
    CAPAService.update_step(capa.id, {'D1_leader_id': '', 'D0_severity': '', 'D1_members': None})
    db_session.refresh(capa)
    assert capa.d1_leader_id is None and capa.d0_severity is None and capa.d1_members == []


def test_api_returns_400_for_unknown_leader(client, db_session, capa):
    db_session.add(Role(code='capa_validator', name='CAPA 編輯',
                        permissions={'capa.view': True, 'capa.edit': True}))
    user = User(username='capa_validator', password='pw', role='capa_validator', is_active=True)
    db_session.add(user)
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)

    response = client.patch(f'/api/capas/{capa.id}/step', headers={'Authorization': f'Bearer {token}'},
                            json={'step': 'D1', 'D1_leader_id': 424242})

    assert response.status_code == 400
    assert response.get_json()['error']['message'] == '負責人不存在（人員代號 424242）'
    assert AuditLog.query.count() == 0
