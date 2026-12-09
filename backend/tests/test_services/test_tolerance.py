
import pytest
from datetime import datetime
from backend.services.tolerance_service import ToleranceService
from backend.models import VendorToleranceMain, VendorToleranceDetail, Vendor

def test_add_tolerance(app, db_session):
    with app.app_context():
        # Setup Vendor
        v = Vendor(name="Test Vendor")
        db_session.add(v)
        db_session.commit()

        data = {
            "材質": "SS400",
            "規格": "100*100",
            "廠商ID": v.id,
            "備註": "Test Note",
            "建立日期": datetime.now(),
            "details": [
                {
                    "測量項目": "OD",
                    "測量位置": "Pos1",
                    "尺寸下限": 9.9,
                    "尺寸上限": 10.1,
                    "公差下限": -0.1,
                    "公差上限": 0.1,
                    "標準值": 10.0,
                    "單位": "mm",
                    "備註": "Detail Note"
                }
            ]
        }
        
        new_id = ToleranceService.add_tolerance(data)
        assert new_id is not None
        
        # Verify DB
        t = db_session.get(VendorToleranceMain, new_id)
        assert t.material == "SS400"
        assert len(t.details) == 1
        assert t.details[0].item == "OD"

def test_check_tolerance_match(app, db_session):
    with app.app_context():
        # Setup Data
        v1 = Vendor(name="Vendor A")
        db_session.add(v1)
        db_session.flush()
        
        # Case 1: Exact Match
        t1 = VendorToleranceMain(material="SUS304", spec="10*10", vendor_id=v1.id)
        db_session.add(t1)
        db_session.flush()

        # 附加一筆明細，並標註特性重要度，驗證 check_tolerance 的序列化會帶出此欄位
        d1 = VendorToleranceDetail(
            main_id=t1.id,
            item="外徑",
            position="",
            dim_min=9.9,
            dim_max=10.1,
            characteristic_class="關鍵"
        )
        db_session.add(d1)

        # Case 2: Partial Spec Match (Wildcard logic handled in code check_tolerance)
        # Service logic: input_spec.startswith(t_spec + '*')

        db_session.commit()

        # Test Exact Match
        args = {"material": "SUS304", "spec": "10*10", "vendor_id": v1.id}
        result = ToleranceService.check_tolerance(args)
        assert result["success"] is True
        assert result["found"] is True
        assert result["tolerance_id"] == t1.id
        assert result["matched_priority"] == 1 # Priority 1: Same Vendor + Same Material + Same Spec
        assert result["tolerances"][0]["特性重要度"] == "關鍵"

def test_check_tolerance_not_found(app, db_session):
    with app.app_context():
        args = {"material": "Unknown", "spec": "10*10"}
        result = ToleranceService.check_tolerance(args)
        assert result["success"] is True
        assert result["found"] is False


def test_search_tolerance_clamps_page_size(app, db_session):
    with app.app_context():
        result = ToleranceService.search_tolerance({"page_size": "5000"})
        assert result["page_size"] == 100


def test_tolerance_parse_spec_values_uses_shared_nominal_parser(app):
    """公差服務的規格解析應與共用解析器保持一致。"""
    with app.app_context():
        assert ToleranceService.parse_spec_values('31.9*2.2*589') == {
            '外徑': 31.9,
            '厚度': 2.2,
            '內徑': 27.5,
            '長度': 589.0,
        }


def test_tolerance_detail_roundtrips_characteristic_class(app, db_session):
    """特性重要度欄位應能透過 add_tolerance 寫入並經 get_tolerance_detail 讀出。"""
    with app.app_context():
        v = Vendor(name="Test Vendor CC")
        db_session.add(v)
        db_session.commit()

        data = {
            "材質": "TEST-CLS",
            "規格": "1*2*3",
            "廠商ID": v.id,
            "備註": "",
            "建立日期": datetime.now(),
            "details": [{
                "測量項目": "外徑", "測量位置": "",
                "尺寸下限": 1.0, "尺寸上限": 2.0,
                "公差下限": None, "公差上限": None,
                "標準值": None, "單位": "mm", "備註": "",
                "特性重要度": "關鍵",
            }],
        }
        new_id = ToleranceService.add_tolerance(data)
        got = ToleranceService.get_tolerance_detail(new_id)
        assert got["details"][0]["特性重要度"] == "關鍵"


# ---------------------------------------------------------------------------
# 匯出：現場查詢用的公差一覽（每家廠商一個分頁、一個產品一列）
# ---------------------------------------------------------------------------
from backend.services.tolerance_export import (  # noqa: E402
    GENERAL_SPEC_LABEL, INDEX_SHEET_NAME, SHARED_SHEET_NAME, LimitText, _page_summary, _paginate,
    describe_limit,
)


def _detail(**kwargs):
    return VendorToleranceDetail(**{'item': '外徑', 'unit': 'mm', **kwargs})


@pytest.mark.parametrize(('detail', 'spec', 'expected'), [
    # 標準值 ± 公差 → 換算允收範圍；小數位數依公差補齊，避免浮點尾數
    (dict(std_val=28.7, tolerance_min=0.0, tolerance_max=0.15), '28.7*5.1',
     LimitText('28.70 ~ 28.85', '28.7 +0.15/-0')),
    (dict(item='厚度', std_val=2.3, tolerance_min=-0.15, tolerance_max=0.15), '34*2.3*505',
     LimitText('2.15 ~ 2.45', '2.3 ±0.15')),
    # 沒填標準值時用規格解析出的名義值（與巡檢判定一致）
    (dict(item='厚度', tolerance_min=-0.15, tolerance_max=0.15), '20*2',
     LimitText('1.85 ~ 2.15', '2 ±0.15')),
    # 通用公差：沒有標準值可換算，只列公差
    (dict(tolerance_min=-0.05, tolerance_max=0.15), None,
     LimitText('+0.15/-0.05', '依產品規格的標準值')),
    # 尺寸上下限是絕對界限；非 mm 單位附在數值後
    (dict(item='韋伯氏硬度', unit='HW', dim_min=10.0, dim_max=12.0), '31.9*2.0',
     LimitText('10 ~ 12 HW')),
    (dict(item='抗拉強度', unit='MPa', dim_min=350.0), '43*35.7', LimitText('≥ 350 MPa')),
    # 形位公差的下限 0 沒有意義，寫成 ≤ 上限
    (dict(item='同心度', dim_min=0.0, dim_max=0.25), '23*2.4*370', LimitText('≤ 0.25')),
    # 尺寸上下限與公差並存：尺寸是適用範圍，以公差為主
    (dict(item='厚度', dim_max=4.0, tolerance_min=-0.05, tolerance_max=0.15), None,
     LimitText('+0.15/-0.05', '適用尺寸 ≤ 4')),
])
def test_describe_limit(detail, spec, expected):
    assert describe_limit(_detail(**detail), spec) == expected


def _seed_export_fixture(db_session):
    vendor_a = Vendor(name='廠商甲')
    vendor_b = Vendor(name='廠商乙')
    db_session.add_all([vendor_a, vendor_b])
    db_session.flush()

    spec_main = VendorToleranceMain(material='6061', spec='10*2', vendor_id=vendor_a.id, note='主檔備註')
    general_main = VendorToleranceMain(material='6061', spec='', vendor_id=vendor_a.id)
    other_main = VendorToleranceMain(material='6063', spec='20*3', vendor_id=vendor_b.id)
    shared_main = VendorToleranceMain(material='6063', spec=None, vendor_id=None)
    db_session.add_all([spec_main, general_main, other_main, shared_main])
    db_session.flush()
    db_session.add_all([
        VendorToleranceDetail(main_id=spec_main.id, item='外徑', std_val=10.0,
                              tolerance_min=-0.1, tolerance_max=0.1, unit='mm',
                              characteristic_class='主要'),
        VendorToleranceDetail(main_id=spec_main.id, item='韋伯氏硬度', dim_min=7.0, dim_max=9.0,
                              unit='HW', note='硬度抽 3 支'),
        VendorToleranceDetail(main_id=general_main.id, item='外徑',
                              tolerance_min=-0.1, tolerance_max=0.1, unit='mm'),
        VendorToleranceDetail(main_id=other_main.id, item='厚度', std_val=3.0,
                              tolerance_min=-0.2, tolerance_max=0.2, unit='mm'),
        VendorToleranceDetail(main_id=shared_main.id, item='外徑',
                              tolerance_min=-0.1, tolerance_max=0.1, unit='mm'),
    ])
    db_session.commit()
    return vendor_a, vendor_b


def _export_workbook(args=None):
    from openpyxl import load_workbook

    return load_workbook(ToleranceService.export_excel(args or {}))


def _sheet_rows(sheet):
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def test_export_splits_vendors_into_sheets_with_index(app, db_session):
    with app.app_context():
        _seed_export_fixture(db_session)

        workbook = _export_workbook()

        # 目錄在最前，產品多的廠商排前面，共用公差放最後
        assert workbook.sheetnames == [INDEX_SHEET_NAME, '廠商甲', '廠商乙', SHARED_SHEET_NAME]
        index = workbook[INDEX_SHEET_NAME]
        links = {c.value: c.hyperlink.location for row in index.iter_rows() for c in row
                 if c.hyperlink and isinstance(c.value, str)}
        assert links == {
            '廠商甲': "'廠商甲'!A1",
            '廠商乙': "'廠商乙'!A1",
            SHARED_SHEET_NAME: f"'{SHARED_SHEET_NAME}'!A1",
        }


def test_export_vendor_sheet_has_one_row_per_product(app, db_session):
    with app.app_context():
        _seed_export_fixture(db_session)

        rows = _sheet_rows(_export_workbook()['廠商甲'])

        assert rows[2] == ['材質', '規格', '外徑', '韋伯氏硬度', '備註']
        # 通用公差排在同材質的有規格產品之前
        general, with_spec = rows[3], rows[4]
        assert general[:2] == ['6061', GENERAL_SPEC_LABEL]
        assert general[2] == '±0.1\n依產品規格的標準值'
        assert general[3] is None
        assert with_spec[:2] == ['6061', '10*2']
        assert with_spec[2] == '★ 9.9 ~ 10.1\n10 ±0.1'      # 主要特性加 ★
        assert with_spec[3] == '7 ~ 9 HW'
        assert with_spec[4] == '主檔備註\n韋伯氏硬度：硬度抽 3 支'
        assert len(rows) == 5


def test_export_is_print_ready(app, db_session):
    with app.app_context():
        _seed_export_fixture(db_session)

        sheet = _export_workbook()['廠商甲']

        assert sheet.page_setup.orientation == 'landscape'
        # 固定縮放比例（不用「寬度縮成一頁」），分頁位置才能預先算好
        assert 10 <= sheet.page_setup.scale <= 100
        assert not sheet.sheet_properties.pageSetUpPr.fitToPage
        assert sheet.print_title_rows == '$3:$3'
        assert sheet.freeze_panes == 'C4'


def test_export_index_lists_page_numbers_matching_footers(app, db_session):
    """目錄自己占第 1 頁，各廠商分頁依序接續；分頁的起始頁碼與頁尾都要和目錄一致。"""
    with app.app_context():
        _seed_export_fixture(db_session)

        workbook = _export_workbook()
        index = workbook[INDEX_SHEET_NAME]

        entries = [r for r in _sheet_rows(index) if isinstance(r[2], int)]
        assert [(r[0], r[1], r[2]) for r in entries] == [
            ('廠商甲', 2, 2), ('廠商乙', 1, 3), (SHARED_SHEET_NAME, 1, 4),
        ]
        assert entries[0][3] == f'6061：{GENERAL_SPEC_LABEL} ～ 10*2（2 筆）'
        assert entries[1][3] == '6063：20*3'
        for title, first_page in (('廠商甲', 2), ('廠商乙', 3), (SHARED_SHEET_NAME, 4)):
            sheet = workbook[title]
            assert sheet.page_setup.firstPageNumber == first_page
            assert sheet.page_setup.useFirstPageNumber
            assert sheet.oddFooter.center.text == '第 &P 頁／共 4 頁'
        assert index.page_setup.firstPageNumber == 1


def test_export_splits_long_vendor_into_pages_listed_in_index(app, db_session):
    """產品多的廠商跨多頁：手動分頁、目錄逐頁列出頁碼與該頁的規格範圍，點頁碼跳到該頁第一列。"""
    with app.app_context():
        vendor = Vendor(name='大廠')
        db_session.add(vendor)
        db_session.flush()
        for n in range(1, 41):
            main = VendorToleranceMain(material='6061', spec=f'{n}*2', vendor_id=vendor.id)
            db_session.add(main)
            db_session.flush()
            db_session.add(VendorToleranceDetail(main_id=main.id, item='外徑', std_val=n,
                                                 tolerance_min=-0.1, tolerance_max=0.1, unit='mm'))
        db_session.commit()

        workbook = _export_workbook()
        sheet = workbook['大廠']
        index = workbook[INDEX_SHEET_NAME]

        breaks = [b.id for b in sheet.row_breaks.brk]
        assert len(breaks) >= 2
        page_count = len(breaks) + 1
        page_cells = [c for row in index.iter_rows(min_col=3, max_col=3) for c in row
                      if isinstance(c.value, int)]
        assert [c.value for c in page_cells] == list(range(2, 2 + page_count))
        # 第 1 頁連到分頁開頭，之後各頁連到該頁第一筆資料列（上一頁分頁位置的下一列）
        targets = [c.hyperlink.location for c in page_cells]
        assert targets == ["'大廠'!A1"] + [f"'大廠'!A{b + 1}" for b in breaks]
        texts = [index.cell(row=c.row, column=4).value for c in page_cells]
        assert texts[0].startswith('6061：1*2 ～ ')
        assert texts[-1].endswith(' ～ 40*2' + f'（{40 - (breaks[-1] - 3)} 筆）')
        # 每頁的筆數加總等於產品數
        assert sum(int(t.rsplit('（', 1)[1].split(' ')[0]) for t in texts) == 40
        assert sheet.oddFooter.center.text == f'第 &P 頁／共 {1 + page_count} 頁'


def test_paginate_fills_each_page_up_to_capacity():
    assert _paginate([10, 10, 10, 10, 10], first_capacity=25, rest_capacity=30) == [[0, 1], [2, 3, 4]]
    # 單列超過一頁高時自成一頁，不會產生空白頁
    assert _paginate([50, 10], first_capacity=25, rest_capacity=30) == [[0], [1]]
    assert _paginate([], first_capacity=25, rest_capacity=30) == [[]]


def test_page_summary_groups_specs_by_material():
    products = [('6061', '10*2'), ('6061', '12*2'), ('6061', '15*2'), ('6063', '20*3'),
                ('', GENERAL_SPEC_LABEL), ('', GENERAL_SPEC_LABEL)]
    assert _page_summary(products) == (
        '6061：10*2 ～ 15*2（3 筆）\n'
        '6063：20*3\n'
        f'（未填材質）：{GENERAL_SPEC_LABEL}（2 筆）'
    )


def test_export_applies_vendor_filter(app, db_session):
    with app.app_context():
        _, vendor_b = _seed_export_fixture(db_session)

        workbook = _export_workbook({'vendor_id': str(vendor_b.id)})

        assert workbook.sheetnames == [INDEX_SHEET_NAME, '廠商乙']
        assert '廠商：廠商乙' in workbook[INDEX_SHEET_NAME]['A2'].value


def test_export_with_no_data_still_writes_index(app, db_session):
    with app.app_context():
        workbook = _export_workbook()

        assert workbook.sheetnames == [INDEX_SHEET_NAME]
        values = [v for row in _sheet_rows(workbook[INDEX_SHEET_NAME]) for v in row if v]
        assert '查無符合條件的公差資料' in values


def test_export_writes_formula_like_user_text_as_plain_string(app, db_session):
    """使用者輸入的廠商名稱、規格、備註以 '=' 開頭時不可被寫成公式；
    廠商名稱含單引號時，目錄的跳轉連結仍要正確跳脫。"""
    with app.app_context():
        vendor = Vendor(name="=HYPERLINK(\"http://evil\",\"x\")'s")
        db_session.add(vendor)
        db_session.flush()
        main = VendorToleranceMain(material='=1+1', spec='=SUM(A1)', vendor_id=vendor.id, note='=cmd')
        db_session.add(main)
        db_session.commit()

        workbook = _export_workbook()
        sheet = workbook[workbook.sheetnames[1]]

        data_row = [c for c in sheet[4]]
        assert data_row[0].data_type == 's' and data_row[0].value == '=1+1'
        assert data_row[1].data_type == 's' and data_row[1].value == '=SUM(A1)'
        assert data_row[-1].data_type == 's' and data_row[-1].value == '=cmd'

        index = workbook[INDEX_SHEET_NAME]
        link_cell = next(c for row in index.iter_rows() for c in row if c.hyperlink)
        assert link_cell.data_type == 's'
        escaped = sheet.title.replace("'", "''")
        assert link_cell.hyperlink.location == f"'{escaped}'!A1"
