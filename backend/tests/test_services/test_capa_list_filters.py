"""CAPA 清單：關鍵字、嚴格度、嚴重度、逾期篩選與距目標結案日天數"""
import datetime
from io import BytesIO

import pytest
from openpyxl import load_workbook

from backend.models import CorrectiveAction, CustomerComplaint, Inspector, NCMR, User
from backend.services.capa_service import CAPAService
from backend.utils import generate_token

TODAY = datetime.date.today()


@pytest.fixture
def capas(db_session):
    """A：NCMR 來源、逾期；B：客訴來源、未到期；C：已結案（過期但不算逾期）。"""
    leader = Inspector(name='王小明')
    ncmr = NCMR(ncmr_number='NCMR-KW-001', vendor='大成鋁業', description='外徑超差', status='矯正中')
    complaint_b = CustomerComplaint(complaint_no='CC-KW-002', customer='久鼎', description='表面刮傷',
                                    complaint_date=TODAY, complaint_type='quality', status='處理中')
    complaint_c = CustomerComplaint(complaint_no='CC-KW-003', customer='歐德美', description='不直',
                                    complaint_date=TODAY, complaint_type='quality', status='已結案')
    db_session.add_all([leader, ncmr, complaint_b, complaint_c])
    db_session.flush()
    a = CorrectiveAction(eight_d_number='CAPA-KW-001', source_type='ncmr', source_id=ncmr.id,
                         ncmr_id=ncmr.id, status='進行中', rigor='完整8D', d0_severity='Major',
                         d1_leader_id=leader.id, d0_deadline=TODAY - datetime.timedelta(days=1))
    b = CorrectiveAction(eight_d_number='CAPA-KW-002', source_type='complaint', source_id=complaint_b.id,
                         status='進行中', rigor='簡化5D', d0_severity='Minor',
                         d0_deadline=TODAY + datetime.timedelta(days=10))
    c = CorrectiveAction(eight_d_number='CAPA-KW-003', source_type='complaint', source_id=complaint_c.id,
                         status='已結案', rigor='簡化5D', d0_severity='Minor',
                         d0_deadline=TODAY - datetime.timedelta(days=30))
    db_session.add_all([a, b, c])
    db_session.commit()
    return a, b, c


def _numbers(**filters):
    return sorted(row['no'] for row in CAPAService.list_capas(**filters)['data'])


@pytest.mark.parametrize('keyword, expected', [
    ('KW-001', ['CAPA-KW-001']),         # 8D單號（也命中 NCMR 單號）
    ('ncmr-kw', ['CAPA-KW-001']),        # NCMR 單號，不分大小寫
    ('大成', ['CAPA-KW-001']),            # NCMR 廠商
    ('外徑', ['CAPA-KW-001']),            # NCMR 不良描述
    ('王小明', ['CAPA-KW-001']),          # 負責人
    ('CC-KW-002', ['CAPA-KW-002']),      # 客訴單號
    ('久鼎', ['CAPA-KW-002']),            # 客戶
    ('刮傷', ['CAPA-KW-002']),            # 客訴不良描述
    ('  不直  ', ['CAPA-KW-003']),        # 前後空白會去掉
    ('%', []),                           # 萬用字元依字面比對
    ('查無此字', []),
])
def test_keyword_matches_capa_source_and_leader(app, capas, keyword, expected):
    assert _numbers(keyword=keyword) == expected


def test_keyword_too_long_is_rejected(app, capas):
    with pytest.raises(ValueError, match='關鍵字'):
        CAPAService.list_capas(keyword='x' * 101)


def test_rigor_and_severity_filters(app, capas):
    assert _numbers(rigor='完整8D') == ['CAPA-KW-001']
    assert _numbers(severity='Minor') == ['CAPA-KW-002', 'CAPA-KW-003']
    with pytest.raises(ValueError, match='嚴格度'):
        CAPAService.list_capas(rigor='其他')
    with pytest.raises(ValueError, match='嚴重度'):
        CAPAService.list_capas(severity='Low')


def test_overdue_only_counts_open_capa_past_deadline(app, capas):
    assert _numbers(overdue=True) == ['CAPA-KW-001']


def test_list_reports_days_to_deadline_for_open_capa(app, capas):
    rows = {row['no']: row for row in CAPAService.list_capas()['data']}

    assert rows['CAPA-KW-001']['days_to_deadline'] == -1
    assert rows['CAPA-KW-002']['days_to_deadline'] == 10
    assert rows['CAPA-KW-003']['days_to_deadline'] is None   # 已結案不計


def test_list_route_and_export_share_filters(client, db_session, capas):
    user = User(username='capa_filter_admin', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    headers = {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}

    listed = client.get('/api/capas', query_string={'q': '大成', 'overdue': '1'}, headers=headers)
    assert listed.status_code == 200
    assert [row['no'] for row in listed.get_json()['data']] == ['CAPA-KW-001']

    exported = client.get('/api/capas/export', query_string={'q': '客訴', 'severity': 'Minor'}, headers=headers)
    assert exported.status_code == 200
    sheet = load_workbook(BytesIO(exported.data)).active
    numbers = [row[0] for row in sheet.iter_rows(min_row=2, values_only=True) if row[0]]
    assert numbers == []   # 「客訴」不在任何欄位內容中（只是來源類型的顯示名稱）

    exported = client.get('/api/capas/export', query_string={'severity': 'Minor'}, headers=headers)
    sheet = load_workbook(BytesIO(exported.data)).active
    numbers = sorted(row[0] for row in sheet.iter_rows(min_row=2, values_only=True) if row[0])
    assert numbers == ['CAPA-KW-002', 'CAPA-KW-003']

    bad = client.get('/api/capas', query_string={'severity': 'Low'}, headers=headers)
    assert bad.status_code == 400


def test_leader_filter_uses_owner_for_legacy_capa(app, db_session, capas):
    a, b, c = capas
    other = Inspector(name='陳大華')
    db_session.add(other)
    db_session.flush()
    b.owner_id = other.id            # 舊單據：沒有 D1 Leader，只有負責人員
    c.d1_leader_id = other.id
    c.owner_id = a.d1_leader_id      # 有 Leader 時以 Leader 為準，負責人員不算
    db_session.commit()

    assert _numbers(leader_id=a.d1_leader_id) == ['CAPA-KW-001']
    assert _numbers(leader_id=other.id) == ['CAPA-KW-002', 'CAPA-KW-003']
    assert _numbers(leader_id=other.id, status='進行中') == ['CAPA-KW-002']
    assert _numbers(leader_id=999999) == []


def test_leader_filter_via_route_and_export(client, db_session, capas):
    a, _, _ = capas
    user = User(username='capa_leader_filter', password='pw', role='admin', is_active=True)
    db_session.add(user)
    db_session.commit()
    headers = {'Authorization': f'Bearer {generate_token(user.id, user.username, user.role, user.token_version)}'}

    listed = client.get('/api/capas', query_string={'leader_id': a.d1_leader_id}, headers=headers)
    assert [row['no'] for row in listed.get_json()['data']] == ['CAPA-KW-001']

    exported = client.get('/api/capas/export', query_string={'leader_id': a.d1_leader_id}, headers=headers)
    sheet = load_workbook(BytesIO(exported.data)).active
    assert [row[0] for row in sheet.iter_rows(min_row=2, values_only=True) if row[0]] == ['CAPA-KW-001']

    bad = client.get('/api/capas', query_string={'leader_id': 'abc'}, headers=headers)
    assert bad.status_code == 400
    assert 'leader_id' in bad.get_json()['error']['message']
