"""CAPA 同類問題：來源單至少兩項特徵相同才列出"""
import datetime

import pytest

from backend.models import CorrectiveAction, CustomerComplaint, NCMR, Role, User
from backend.services.capa_similar import similar_capas
from backend.utils import generate_token


def _headers(user):
    return {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}


_seq = {'n': 0}


def _ncmr_capa(db_session, vendor='久鼎', material='6061-F', spec='31.9*2.45', category='E', **capa):
    _seq['n'] += 1
    n = _seq['n']
    ncmr = NCMR(ncmr_number=f'NCMR-SIM-{n}', date=datetime.date(2026, 1, 1), source='進料',
                vendor=vendor, material=material, product_info=spec, defect_category=category,
                description=f'不良 {n}', status='矯正中')
    db_session.add(ncmr)
    db_session.flush()
    ca = CorrectiveAction(eight_d_number=f'CAPA-SIM-{n}', status=capa.pop('status', '進行中'),
                          rigor='簡化5D', source_type='ncmr', source_id=ncmr.id, ncmr_id=ncmr.id, **capa)
    db_session.add(ca)
    db_session.commit()
    return ca


def _complaint_capa(db_session, customer='久鼎', material='6061-F', spec='31.9*2.45', category='外觀不良'):
    _seq['n'] += 1
    n = _seq['n']
    cc = CustomerComplaint(complaint_no=f'CC-SIM-{n}', customer=customer, complaint_date=datetime.date(2026, 1, 1),
                           material=material, spec=spec, defect_category=category, description=f'客訴 {n}')
    db_session.add(cc)
    db_session.flush()
    ca = CorrectiveAction(eight_d_number=f'CAPA-SIM-{n}', status='進行中', rigor='簡化5D',
                          source_type='complaint', source_id=cc.id)
    db_session.add(ca)
    db_session.commit()
    return ca


def test_lists_similar_with_reasons_and_past_fixes(app, db_session):
    old = _ncmr_capa(db_session, status='已結案', d4_root_cause='模具磨耗', d5_action='縮短換模週期',
                     d8_close_date=datetime.date(2026, 3, 1), follow_up_verdict='有效')
    base = _ncmr_capa(db_session)

    items = similar_capas(base.id)

    assert len(items) == 1
    item = items[0]
    assert item['no'] == old.eight_d_number
    assert item['reasons'] == ['同廠商／客戶', '同材質', '同規格', '同不良類別']
    assert (item['root_cause'], item['action'], item['close_date'], item['follow_up_verdict']) == (
        '模具磨耗', '縮短換模週期', '2026-03-01', '有效')
    assert item['source_type'] == 'ncmr' and item['party'] == '久鼎'


def test_single_match_is_not_similar(app, db_session):
    _ncmr_capa(db_session, vendor='旭東', material='7050-O', spec='22*1', category='E')   # 只有類別相同
    base = _ncmr_capa(db_session)

    assert similar_capas(base.id) == []


def test_normalizes_spec_and_material_tokens(app, db_session):
    _complaint_capa(db_session, customer='安泰', material='7005-F、6061-F', spec='31.9 x 2.45', category='尺寸不良')
    base = _ncmr_capa(db_session, vendor='其他', category='E')

    items = similar_capas(base.id)

    assert [i['reasons'] for i in items] == [['同材質', '同規格']]


def test_category_only_compared_within_same_source_type(app, db_session):
    # 客訴類別與 NCMR 代碼同字也不算；只剩廠商相同 → 不列出
    _complaint_capa(db_session, customer='久鼎', material='7075-O', spec='99*9', category='E')
    base = _ncmr_capa(db_session)

    assert similar_capas(base.id) == []


def test_same_party_and_material_without_problem_feature_is_not_similar(app, db_session):
    _ncmr_capa(db_session, spec='1*1', category='X')   # 同廠商＋同材質，但不良與規格都不同
    base = _ncmr_capa(db_session)

    assert similar_capas(base.id) == []


def test_orders_by_match_count_then_newest_and_limits(app, db_session):
    two_a = _ncmr_capa(db_session, vendor='旭東', material='7050-O')     # 同規格＋類別
    four = _ncmr_capa(db_session)                                         # 四項
    two_b = _ncmr_capa(db_session, vendor='旭東', material='7050-O')     # 同規格＋類別（較新）
    for _ in range(4):
        _ncmr_capa(db_session, spec='3*3')                                # 廠商＋材質＋類別
    base = _ncmr_capa(db_session)

    items = similar_capas(base.id)

    assert len(items) == 5
    assert items[0]['id'] == four.id
    ids = [i['id'] for i in items]
    assert two_a.id not in ids and two_b.id not in ids   # 符合項目較少者排在後面被擠掉


def test_excludes_deleted_and_self(app, db_session):
    gone = _ncmr_capa(db_session)
    gone.deleted_at = datetime.datetime(2026, 2, 1)
    db_session.commit()
    base = _ncmr_capa(db_session)

    assert similar_capas(base.id) == []
    assert similar_capas(999999) is None


def test_similar_api_permission_and_404(client, db_session):
    base = _ncmr_capa(db_session)
    admin = User(username='capa_sim_admin', password='pw', role='admin', is_active=True)
    db_session.add(Role(code='no_capa_sim', name='無 CAPA', permissions={'ncmr.view': True}))
    outsider = User(username='capa_sim_outsider', password='pw', role='no_capa_sim', is_active=True)
    db_session.add_all([admin, outsider])
    db_session.commit()

    assert client.get(f'/api/capas/{base.id}/similar', headers=_headers(admin)).get_json() == []
    assert client.get(f'/api/capas/{base.id}/similar', headers=_headers(outsider)).status_code == 403
    assert client.get('/api/capas/999999/similar', headers=_headers(admin)).status_code == 404
