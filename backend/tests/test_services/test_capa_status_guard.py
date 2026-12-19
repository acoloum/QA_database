"""CAPA 狀態只能經由結案／重新開啟變更，步驟儲存不可繞過結案 gate"""
import pytest

from backend.models import AuditLog, CorrectiveAction, NCMR, Role, User
from backend.services.capa_service import CAPAService
from backend.utils import generate_token


def _headers(user):
    return {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}


@pytest.fixture
def editor(db_session):
    """只有編輯權限、沒有結案權限的使用者。"""
    db_session.add(Role(code='capa_editor', name='CAPA 編輯',
                        permissions={'capa.view': True, 'capa.edit': True}))
    user = User(username='capa_status_editor', password='pw', role='capa_editor', is_active=True)
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def capa(db_session):
    ncmr = NCMR(ncmr_number='NCMR-STATUS-001', source='進料', description='外徑超差', status='矯正中')
    ca = CorrectiveAction(eight_d_number='CAPA-STATUS-001', status='進行中', rigor='完整8D',
                          confirmed_steps=[], ncmr=ncmr, d4_root_cause='刀具磨耗')
    db_session.add(ca)
    db_session.commit()
    return ca


@pytest.mark.parametrize('key', ['status', '狀態'])
def test_patch_step_cannot_close_capa(client, db_session, editor, capa, key):
    response = client.patch(f'/api/capas/{capa.id}/step', headers=_headers(editor),
                            json={'step': 'D4', key: '已結案', 'D4_root_cause': '換刀週期過長'})

    assert response.status_code == 400
    assert '不可變更狀態' in response.get_json()['error']['message']
    db_session.refresh(capa)
    assert capa.status == '進行中'
    assert capa.d4_root_cause == '刀具磨耗'          # 整筆拒絕，其他欄位也未寫入
    assert capa.ncmr.status == '矯正中'
    assert AuditLog.query.count() == 0


def test_update_step_rejects_status_even_if_unchanged(app, db_session, capa):
    with pytest.raises(ValueError, match='不可變更狀態'):
        CAPAService.update_step(capa.id, {'status': '進行中'})


def test_editor_without_close_permission_cannot_close(client, db_session, editor, capa):
    response = client.post(f'/api/capas/{capa.id}/close', headers=_headers(editor),
                           json={'D8_confirmation': '追蹤 3 批無異常'})

    assert response.status_code == 403
    db_session.refresh(capa)
    assert capa.status == '進行中'
