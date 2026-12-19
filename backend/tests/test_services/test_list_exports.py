"""NCMR／CAPA／客訴列表匯出 Excel 的路由與服務測試。"""
import datetime
from io import BytesIO

import pytest
from openpyxl import load_workbook

from backend.models import NCMR, CorrectiveAction, CustomerComplaint, Role, User
from backend.services import list_export
from backend.utils import generate_token, hash_password


def _headers(db_session, permissions, username):
    role_code = f'{username}_role'
    db_session.add(Role(code=role_code, name='匯出測試角色', permissions=permissions))
    user = User(username=username, password=hash_password('pw12345678'),
                role=role_code, is_active=True)
    db_session.add(user)
    db_session.commit()
    token = generate_token(user.id, user.username, user.role, user.token_version)
    return {'Authorization': f'Bearer {token}'}


def _rows(response):
    """把回應的 xlsx 讀成 (標題列, 資料列)。"""
    workbook = load_workbook(BytesIO(response.data), read_only=True)
    rows = [list(r) for r in workbook.active.iter_rows(values_only=True)]
    return rows[0], rows[1:]


def _col(header, row, title):
    return row[header.index(title)]


@pytest.fixture
def seeded(db_session):
    ncmr_a = NCMR(ncmr_number='NCMR-EXP-001', date=datetime.date(2026, 3, 1), source='進料',
                  vendor='甲廠商', material='6061', product_info='10*1*100',
                  quantity=100, defect_quantity=5, description='尺寸超差', status='待處理')
    ncmr_b = NCMR(ncmr_number='NCMR-EXP-002', date=datetime.date(2026, 4, 1), source='製程',
                  vendor='乙廠商', material='6063', product_info='20*2*200',
                  quantity=50, defect_quantity=2, description='表面刮傷', status='已結案')
    ncmr_deleted = NCMR(ncmr_number='NCMR-EXP-DEL', date=datetime.date(2026, 3, 5), source='進料',
                        vendor='甲廠商', material='6061', status='待處理')
    complaint = CustomerComplaint(
        complaint_no='CC-EXP-001', customer='丙客戶', complaint_date=datetime.date(2026, 3, 10),
        material='6061', spec='10*1*100', extrusion_nos=['E01', 'E02'], description='客戶反映毛邊',
        complaint_type='warranty', severity='Major', status='處理中', is_repeat=True,
        initial_reply_deadline=datetime.date(2026, 3, 12),
    )
    complaint_closed = CustomerComplaint(
        complaint_no='CC-EXP-002', customer='丁客戶', complaint_date=datetime.date(2026, 5, 1),
        description='包裝破損', complaint_type='quality', status='已結案',
    )
    db_session.add_all([ncmr_a, ncmr_b, ncmr_deleted, complaint, complaint_closed])
    db_session.commit()
    ncmr_deleted.soft_delete()

    capa_ncmr = CorrectiveAction(
        eight_d_number='8D-EXP-001', source_type='ncmr', source_id=ncmr_a.id, ncmr_id=ncmr_a.id,
        status='進行中', rigor='完整8D', d0_severity='Major', d4_root_cause='模具磨耗',
    )
    capa_complaint = CorrectiveAction(
        eight_d_number='8D-EXP-002', source_type='complaint', source_id=complaint.id,
        status='已結案', rigor='簡化5D', d5_action='簡化版永久對策',
    )
    db_session.add_all([capa_ncmr, capa_complaint])
    db_session.commit()
    complaint.related_capa_id = capa_complaint.id
    db_session.commit()
    return {'ncmr_a': ncmr_a, 'complaint': complaint}


# ── NCMR ─────────────────────────────────────────────────────
def test_ncmr_export_applies_list_filters_and_skips_soft_deleted(client, db_session, seeded):
    headers = _headers(db_session, {'ncmr.view': True}, 'ncmr_exporter')

    response = client.get('/api/ncmr/export?vendor=甲', headers=headers)

    assert response.status_code == 200
    assert response.mimetype == list_export.XLSX_MIMETYPE
    assert 'attachment' in response.headers['Content-Disposition']
    header, rows = _rows(response)
    assert [r[header.index('單號')] for r in rows] == ['NCMR-EXP-001']
    row = rows[0]
    assert _col(header, row, '規格') == '10*1*100'
    assert _col(header, row, '不合格數量') == 5
    assert _col(header, row, 'CAPA狀態') == '進行中'


def test_ncmr_export_orders_newest_first(client, db_session, seeded):
    headers = _headers(db_session, {'ncmr.view': True}, 'ncmr_exporter_all')

    _, rows = _rows(client.get('/api/ncmr/export', headers=headers))

    assert [r[0] for r in rows] == ['NCMR-EXP-002', 'NCMR-EXP-001']


def test_ncmr_export_rejects_bad_date(client, db_session):
    headers = _headers(db_session, {'ncmr.view': True}, 'ncmr_exporter_bad')

    response = client.get('/api/ncmr/export?date_from=2026-13-40', headers=headers)

    assert response.status_code == 400


# ── 客訴 ─────────────────────────────────────────────────────
def test_complaint_export_maps_labels_capa_number_and_overdue(client, db_session, seeded):
    headers = _headers(db_session, {'complaint.view': True}, 'complaint_exporter')

    response = client.get('/api/complaints/export?status=處理中', headers=headers)

    assert response.status_code == 200
    header, rows = _rows(response)
    assert len(rows) == 1
    row = rows[0]
    assert _col(header, row, '客訴單號') == 'CC-EXP-001'
    assert _col(header, row, '客訴類型') == '保固申請'
    assert _col(header, row, '擠製編號') == 'E01、E02'
    assert _col(header, row, '重複客訴') == '是'
    assert _col(header, row, '關聯CAPA') == '8D-EXP-002'
    assert _col(header, row, '初步回覆期限') == '2026-03-12'
    assert _col(header, row, '逾期天數') > 0


# ── CAPA ─────────────────────────────────────────────────────
def test_capa_export_includes_source_info_and_legacy_fallback(client, db_session, seeded):
    headers = _headers(db_session, {'capa.view': True}, 'capa_exporter')

    response = client.get('/api/capas/export', headers=headers)

    assert response.status_code == 200
    header, rows = _rows(response)
    by_no = {r[0]: r for r in rows}
    assert set(by_no) == {'8D-EXP-001', '8D-EXP-002'}

    from_ncmr = by_no['8D-EXP-001']
    assert _col(header, from_ncmr, '來源類型') == 'NCMR'
    assert _col(header, from_ncmr, '來源單號') == 'NCMR-EXP-001'
    assert _col(header, from_ncmr, '廠商／客戶') == '甲廠商'
    assert _col(header, from_ncmr, 'D4 根本原因') == '模具磨耗'

    from_complaint = by_no['8D-EXP-002']
    assert _col(header, from_complaint, '來源類型') == '客訴'
    assert _col(header, from_complaint, '來源單號') == 'CC-EXP-001'
    assert _col(header, from_complaint, '廠商／客戶') == '丙客戶'
    assert _col(header, from_complaint, 'D5 永久對策') == '簡化版永久對策'


def test_capa_export_filters_by_source_type(client, db_session, seeded):
    headers = _headers(db_session, {'capa.view': True}, 'capa_exporter_src')

    _, rows = _rows(client.get('/api/capas/export?source_type=complaint', headers=headers))

    assert [r[0] for r in rows] == ['8D-EXP-002']


# ── 共用：公式注入、權限與上限 ───────────────────────────────
def test_export_writes_formula_like_text_as_plain_string():
    """以 '=' 開頭的使用者文字不可被寫成公式。"""
    output = list_export.build_list_workbook(
        '測試', [('描述', 20)], [['=HYPERLINK("http://evil","點我")'], ['+1'], ['一般文字']],
    )
    sheet = load_workbook(output).active
    cell = sheet['A2']
    assert cell.data_type == 's'
    assert cell.value == '=HYPERLINK("http://evil","點我")'
    assert sheet['A3'].value == '+1'
    assert sheet['A4'].value == '一般文字'


# ── 共用：權限與上限 ─────────────────────────────────────────
@pytest.mark.parametrize('path', ['/api/ncmr/export', '/api/capas/export', '/api/complaints/export'])
def test_export_requires_view_permission(client, db_session, path):
    headers = _headers(db_session, {}, 'no_view_exporter')

    response = client.get(path, headers=headers)

    assert response.status_code == 403


@pytest.mark.parametrize(
    ('path', 'permission'),
    [
        ('/api/ncmr/export', 'ncmr.view'),
        ('/api/capas/export', 'capa.view'),
        ('/api/complaints/export', 'complaint.view'),
    ],
)
def test_export_over_limit_is_rejected(client, db_session, seeded, monkeypatch, path, permission):
    monkeypatch.setattr(list_export, 'EXPORT_MAX_ROWS', 1)
    headers = _headers(db_session, {permission: True}, f'limit_{permission.split(".")[0]}')

    response = client.get(path, headers=headers)

    assert response.status_code == 422
    error = response.get_json()['error']
    assert error['code'] == 'EXPORT_TOO_LARGE'
    assert error['details'] == {'total': 2, 'limit': 1}
