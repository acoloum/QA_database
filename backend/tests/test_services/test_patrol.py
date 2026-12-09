import numpy as np
import pytest
from datetime import date
from sqlalchemy import event
from backend.extensions import db
from backend.services.patrol_service import PatrolService
from backend.models import (
    Machine, Operator, Inspector, PatrolMain, PatrolDetail,
    ExtrusionToleranceMain, ExtrusionToleranceDetail,
    VendorToleranceMain, VendorToleranceDetail, Vendor,
    SpcStudy, SpcStudyVersion, SpcLimitVersion,
)
from backend.services.spc_adapters.common import canonical_process_stream


def test_get_history_is_ng_true(app, db_session):
    """量測值超出押出公差時，is_ng 應為 True（標準值從規格 10*2 解析 → 外徑=10）"""
    with app.app_context():
        et_main = ExtrusionToleranceMain(material='SUS304', spec='10*2')
        db_session.add(et_main)
        db_session.flush()
        # 相對公差 ±0.5，無 std_val；標準值由規格解析 → 10.0
        # 絕對界限：[9.5, 10.5]
        db_session.add(ExtrusionToleranceDetail(
            main_id=et_main.id, item='外徑',
            tolerance_min=0.5, tolerance_max=0.5
        ))

        patrol = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=9.0, max_val=10.2  # 9.0 < 9.5 → NG
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        assert len(result['data']) == 1
        row = result['data'][0]
        assert row['is_ng'] is True
        assert row['tol_found'] is True


def test_get_history_is_ng_false(app, db_session):
    """量測值在公差範圍內時，is_ng 應為 False（標準值從規格 10*2 解析 → 外徑=10）"""
    with app.app_context():
        et_main = ExtrusionToleranceMain(material='SUS304', spec='10*2')
        db_session.add(et_main)
        db_session.flush()
        # 相對公差 ±0.5，無 std_val；標準值由規格解析 → 10.0
        # 絕對界限：[9.5, 10.5]
        db_session.add(ExtrusionToleranceDetail(
            main_id=et_main.id, item='外徑',
            tolerance_min=0.5, tolerance_max=0.5
        ))

        patrol = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=9.6, max_val=10.4  # 在 [9.5, 10.5] 內 → 合格
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        assert row['is_ng'] is False
        assert row['tol_found'] is True


def test_get_history_tol_not_found(app, db_session):
    """查無押出公差資料時，tol_found 應為 False，is_ng 應為 False"""
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material='UNKNOWN_MAT', spec='99*99')
        db_session.add(patrol)
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        assert row['tol_found'] is False
        assert row['is_ng'] is False


def test_get_history_concentricity_ng(app, db_session):
    """同心度（厚度 max_val - min_val）超差時，is_ng 應為 True
    tolerance_min=0, tolerance_max=0.3 → 同心度允許範圍 [0, 0.3]
    """
    with app.app_context():
        et_main = ExtrusionToleranceMain(material='SUS304', spec='10*2')
        db_session.add(et_main)
        db_session.flush()
        # tolerance_min=0 代表同心度下限=0，tolerance_max=0.3 代表絕對上限
        db_session.add(ExtrusionToleranceDetail(
            main_id=et_main.id, item='同心度',
            tolerance_min=0.0, tolerance_max=0.3
        ))

        patrol = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        # 同心度 = 1.5 - 0.8 = 0.7，超出上限 0.3 → NG
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='厚度', position='前段',
            min_val=0.8, max_val=1.5
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        assert row['is_ng'] is True
        assert row['tol_found'] is True


def test_relative_tolerance_wins_over_applicability_dim_limit(app, db_session):
    """相對公差同列另填「尺寸上限」時，尺寸上限是適用範圍，下限仍須以標準值－公差判定。

    重現巡檢 ID 2018：厚度 +0.15/-0.05、尺寸上限 4.0，規格 62.5*2.3 → 厚度界限 2.25~2.45；
    後段厚度最小值 2.18 低於 2.25，舊邏輯只剩上限 4.0 而判為合格。
    """
    with app.app_context():
        vendor = Vendor(name='廠商丙')
        db_session.add(vendor)
        db_session.flush()
        # 尺寸上下限只存在廠商公差；同廠商同材質、無規格（通用）
        vt_main = VendorToleranceMain(vendor_id=vendor.id, material='6061-F', spec='')
        db_session.add(vt_main)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_main.id, item='厚度',
            tolerance_min=-0.05, tolerance_max=0.15, dim_max=4.0,
        ))

        patrol = PatrolMain(
            date=date(2026, 1, 1), material='6061-F', spec='62.5*2.3', customer_id=vendor.id,
        )
        db_session.add(patrol)
        db_session.flush()
        detail = PatrolDetail(
            main_id=patrol.id, group=1, item='厚度', position='後段',
            min_val=2.18, max_val=2.40,
        )
        db_session.add(detail)
        db_session.commit()

        row = PatrolService.get_history({'page': 1, 'per_page': 20})['data'][0]
        assert row['is_ng'] is True
        assert PatrolService._compute_is_ng([detail], '6061-F', '62.5*2.3', vendor.id) is True


def test_resolve_limits_uses_dim_limits_without_relative_tolerance():
    """只有尺寸上/下限（絕對界限）時照舊直接採用；有相對公差但算不出標準值時也退回尺寸界限。"""
    assert PatrolService._resolve_limits({'尺寸下限': 85.0, '尺寸上限': 86.0}, 85.5) == (85.0, 86.0)
    assert PatrolService._resolve_limits(
        {'尺寸上限': 4.0, '公差下限': -0.05, '公差上限': 0.15}, None,
    ) == (None, 4.0)
    lsl, usl = PatrolService._resolve_limits(
        {'尺寸上限': 4.0, '公差下限': -0.05, '公差上限': 0.15}, 2.3,
    )
    assert lsl == pytest.approx(2.25)
    assert usl == pytest.approx(2.45)


def test_get_history_tol_cache_called_once_per_combo(app, db_session, monkeypatch):
    """相同 (material, spec) 的多筆記錄，公差只查詢一次"""
    with app.app_context():
        call_count = {'n': 0}
        from backend.services import extrusion_tolerance_service as ets_mod
        original_check = ets_mod.ExtrusionToleranceService.check

        def counting_check(args):
            call_count['n'] += 1
            return original_check(args)

        monkeypatch.setattr(ets_mod.ExtrusionToleranceService, 'check', staticmethod(counting_check))

        for _ in range(3):
            patrol = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*10*100')
            db_session.add(patrol)
        db_session.commit()

        PatrolService.get_history({'page': 1, 'per_page': 20})
        # 3 筆記錄，相同 combo，只應呼叫 1 次
        assert call_count['n'] == 1


def test_get_history_no_material(app, db_session):
    """記錄無材質時，tol_found 應為 False，is_ng 應為 False"""
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material=None, spec=None)
        db_session.add(patrol)
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        assert row['tol_found'] is False
        assert row['is_ng'] is False


def test_get_history_clamps_per_page(app, db_session):
    with app.app_context():
        for i in range(101):
            db_session.add(PatrolMain(date=date(2026, 1, 1), material=f'MAT-{i}', spec='10*2'))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 5000})

        assert len(result['data']) == 100
        assert result['total'] == 101


def test_get_history_prefers_extrusion_over_vendor(app, db_session):
    """擠壓公差優先於廠商公差：兩者同時存在時，套用擠壓公差"""
    with app.app_context():
        vendor = Vendor(name='廠商甲')
        db_session.add(vendor)
        db_session.flush()

        # 廠商公差：外徑標準值 10.0，公差 ±0.1（嚴，允許 9.9–10.1）
        vt_main = VendorToleranceMain(
            vendor_id=vendor.id, material='6061', spec='10*2'
        )
        db_session.add(vt_main)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_main.id, item='外徑',
            std_val=10.0, tolerance_min=0.1, tolerance_max=0.1
        ))

        # 擠壓公差：外徑標準值 10.0，公差 ±1.0（寬鬆，允許 9.0–11.0）
        et_main = ExtrusionToleranceMain(material='6061', spec='10*2*100')
        db_session.add(et_main)
        db_session.flush()
        db_session.add(ExtrusionToleranceDetail(
            main_id=et_main.id, item='外徑',
            std_val=10.0, tolerance_min=1.0, tolerance_max=1.0
        ))

        # 巡檢紀錄：外徑 = 10.5（超出廠商公差 ±0.1，但在擠壓公差 ±1.0 內）
        patrol = PatrolMain(
            date=date(2026, 1, 1),
            material='6061', spec='10*2*100',
            customer_id=vendor.id
        )
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=10.5, max_val=10.5
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        # 擠壓公差優先（±1.0），10.5 在 9.0–11.0 內 → is_ng=False
        assert row['is_ng'] is False
        assert row['tol_found'] is True


def test_get_history_fallback_to_vendor_when_no_extrusion(app, db_session):
    """無擠壓公差時，fallback 使用廠商專屬公差（桶 1-4）"""
    with app.app_context():
        vendor = Vendor(name='廠商乙')
        db_session.add(vendor)
        db_session.flush()

        # 只有廠商公差，無擠壓公差
        vt_main = VendorToleranceMain(
            vendor_id=vendor.id, material='6061', spec='10*2'
        )
        db_session.add(vt_main)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_main.id, item='外徑',
            std_val=10.0, tolerance_min=0.1, tolerance_max=0.1
        ))

        # 巡檢紀錄：外徑 = 10.5（超出廠商公差 ±0.1 → NG）
        patrol = PatrolMain(
            date=date(2026, 1, 1),
            material='6061', spec='10*2*100',
            customer_id=vendor.id
        )
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=10.5, max_val=10.5
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        # 無擠壓公差，fallback 廠商公差（±0.1），10.5 > 10.1 → is_ng=True
        assert row['is_ng'] is True
        assert row['tol_found'] is True


def test_get_history_vendor_tolerance_cache_isolation(app, db_session):
    """相同 material+spec 但不同廠商時，各自套用各自的廠商公差，不互相污染"""
    with app.app_context():
        vendor_a = Vendor(name='廠商甲')
        vendor_b = Vendor(name='廠商乙')
        db_session.add_all([vendor_a, vendor_b])
        db_session.flush()

        # 廠商甲公差：外徑 ±0.1（嚴）
        vt_a = VendorToleranceMain(vendor_id=vendor_a.id, material='6061', spec='10*2')
        db_session.add(vt_a)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_a.id, item='外徑',
            std_val=10.0, tolerance_min=0.1, tolerance_max=0.1
        ))

        # 廠商乙公差：外徑 ±2.0（寬）
        vt_b = VendorToleranceMain(vendor_id=vendor_b.id, material='6061', spec='10*2')
        db_session.add(vt_b)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_b.id, item='外徑',
            std_val=10.0, tolerance_min=2.0, tolerance_max=2.0
        ))

        # 廠商甲巡檢：外徑 10.5 → 超出甲的 ±0.1 → NG
        patrol_a = PatrolMain(
            date=date(2026, 1, 1), material='6061', spec='10*2*100',
            customer_id=vendor_a.id
        )
        db_session.add(patrol_a)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol_a.id, group=1, item='外徑', position='前段',
            min_val=10.5, max_val=10.5
        ))

        # 廠商乙巡檢：外徑 10.5 → 在乙的 ±2.0 內 → OK
        patrol_b = PatrolMain(
            date=date(2026, 1, 2), material='6061', spec='10*2*100',
            customer_id=vendor_b.id
        )
        db_session.add(patrol_b)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol_b.id, group=1, item='外徑', position='前段',
            min_val=10.5, max_val=10.5
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        rows = {r['cust_name']: r for r in result['data']}

        assert rows['廠商甲']['is_ng'] is True
        assert rows['廠商乙']['is_ng'] is False


def test_get_history_no_customer_id_unchanged(app, db_session):
    """無廠商（customer_id=None）時，行為與修改前相同（fallback 到押出公差）"""
    with app.app_context():
        et_main = ExtrusionToleranceMain(material='6061', spec='10*2*100')
        db_session.add(et_main)
        db_session.flush()
        db_session.add(ExtrusionToleranceDetail(
            main_id=et_main.id, item='外徑',
            std_val=10.0, tolerance_min=1.0, tolerance_max=1.0
        ))

        # 無廠商巡檢：外徑 10.5（在押出公差 ±1.0 內，9.0–11.0）
        patrol = PatrolMain(
            date=date(2026, 1, 1), material='6061', spec='10*2*100',
            customer_id=None
        )
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=10.5, max_val=10.5
        ))
        db_session.commit()

        result = PatrolService.get_history({'page': 1, 'per_page': 20})
        row = result['data'][0]
        assert row['tol_found'] is True
        assert row['is_ng'] is False


def _seed_patrol_rows(db_session, count, start_day):
    machine = Machine(name='M1')
    operator = Operator(name='OP1')
    inspector = Inspector(name='I1')
    vendor = Vendor(name='客戶甲')
    db_session.add_all([machine, operator, inspector, vendor])
    db_session.flush()

    for idx in range(count):
        patrol = PatrolMain(
            date=date(2026, 1, start_day + idx),
            machine_id=machine.id,
            operator_id=operator.id,
            inspector_id=inspector.id,
            customer_id=vendor.id,
            material='6061',
            spec='10*2',
        )
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id,
            group=1,
            item='外徑',
            position='前段',
            min_val=10.0,
            max_val=10.1,
        ))
    db_session.commit()


def _count_detail_selects(callback):
    statements = []

    def track_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(db.engine, 'before_cursor_execute', track_sql)
    try:
        callback()
    finally:
        event.remove(db.engine, 'before_cursor_execute', track_sql)

    return len([
        statement for statement in statements
        if '巡檢子檔' in statement and statement.lstrip().upper().startswith('SELECT')
    ])


def test_export_excel_batches_patrol_details(app, db_session):
    """匯出巡檢 Excel 時，子檔查詢次數不得隨資料筆數增加（避免 N+1）。

    匯出改為兩趟串流（先掃組別決定表頭、再逐批寫列）後，子檔查詢固定為兩次；
    這裡直接比較不同資料量下的查詢次數，而非釘住某個magic number。
    """
    with app.app_context():
        _seed_patrol_rows(db_session, count=5, start_day=1)
        few = _count_detail_selects(lambda: PatrolService.export_excel({}))

        _seed_patrol_rows(db_session, count=15, start_day=6)
        many = _count_detail_selects(lambda: PatrolService.export_excel({}))

        assert few == many, f'子檔查詢次數隨筆數變動：{few} → {many}'
        assert many <= 2


def test_get_patrol_details_returns_all_rows_with_exclusion_status(app, db_session):
    """取得單筆巡檢記錄的全部量測明細，含各筆的排除狀態
    涵蓋同一 main_id 下多筆明細（跨測量項目與測量位置），確認各筆能以
    （組別、測量項目、測量位置）正確區分，而非僅驗證「有資料」。
    """
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material='6061', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=9.8, max_val=10.2
        ))
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='內徑', position='前段',
            min_val=5.8, max_val=6.2
        ))
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='中段',
            min_val=9.7, max_val=10.1
        ))
        db_session.commit()

        details = PatrolService.get_patrol_details(patrol.id)
        assert len(details) == 3

        rows_by_key = {(d['組別'], d['測量項目'], d['測量位置']): d for d in details}
        assert set(rows_by_key.keys()) == {
            (1, '外徑', '前段'),
            (1, '內徑', '前段'),
            (1, '外徑', '中段'),
        }

        od_front = rows_by_key[(1, '外徑', '前段')]
        assert od_front['最小值'] == pytest.approx(9.8)
        assert od_front['最大值'] == pytest.approx(10.2)
        assert od_front['排除統計'] is False
        assert od_front['排除原因'] is None

        id_front = rows_by_key[(1, '內徑', '前段')]
        assert id_front['最小值'] == pytest.approx(5.8)
        assert id_front['最大值'] == pytest.approx(6.2)

        od_mid = rows_by_key[(1, '外徑', '中段')]
        assert od_mid['最小值'] == pytest.approx(9.7)
        assert od_mid['最大值'] == pytest.approx(10.1)


def test_set_patrol_detail_exclusion_requires_reason(app, db_session):
    """標示離群值時，未填原因應拋出 ValueError（§6.6）"""
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material='6061', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        detail = PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=9.8, max_val=10.2
        )
        db_session.add(detail)
        db_session.commit()

        with pytest.raises(ValueError, match='原因'):
            PatrolService.set_patrol_detail_exclusion(detail.id, excluded=True, reason='')


def test_set_patrol_detail_exclusion_round_trips(app, db_session):
    """標示離群後可恢復計入，恢復時清除排除原因"""
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material='6061', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        detail = PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=9.8, max_val=10.2
        )
        db_session.add(detail)
        db_session.commit()

        result = PatrolService.set_patrol_detail_exclusion(detail.id, excluded=True, reason='量測儀器故障')
        assert result['排除統計'] is True
        assert result['排除原因'] == '量測儀器故障'

        result = PatrolService.set_patrol_detail_exclusion(
            detail.id, excluded=False, reason='重測確認原量測有效'
        )
        assert result['排除統計'] is False
        assert result['排除原因'] is None


def test_set_patrol_detail_exclusion_raises_for_missing_id(app, db_session):
    with app.app_context():
        with pytest.raises(ValueError, match='不存在'):
            PatrolService.set_patrol_detail_exclusion(999999, excluded=True, reason='測試')


def test_get_spc_excludes_marked_outlier_from_stats(app, db_session):
    """標示為離群的量測明細應排除於統計計算之外，並反映於 excluded_count"""
    with app.app_context():
        for i in range(6):
            patrol = PatrolMain(date=date(2026, 1, i + 1), material='6061', spec='10*2')
            db_session.add(patrol)
            db_session.flush()
            db_session.add(PatrolDetail(
                main_id=patrol.id, group=1, item='外徑', position='前段',
                min_val=9.9, max_val=10.1
            ))
        db_session.commit()

        baseline = PatrolService.get_spc({'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'})
        assert baseline['excluded_count'] == 0
        assert len(baseline['avgs']) == 6

        target_detail = PatrolDetail.query.join(PatrolMain).filter(
            PatrolMain.date == date(2026, 1, 1)
        ).first()
        PatrolService.set_patrol_detail_exclusion(target_detail.id, excluded=True, reason='量測異常')

        result = PatrolService.get_spc({'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'})
        assert result['excluded_count'] == 1


def test_patrol_spc_uses_common_2026_contract_and_keeps_legacy_mapping(
    app, db_session
):
    """巡檢即時統計與出貨共用同一管制圖與適用性契約。"""
    with app.app_context():
        for index in range(5):
            main = PatrolMain(
                date=date(2026, 7, index + 1), material="6061", spec="10*1*100"
            )
            db_session.add(main)
            db_session.flush()
            db_session.add(PatrolDetail(
                main_id=main.id, group=1, item="外徑", position="前段",
                min_val=9.8 + index * 0.01, max_val=10.2 + index * 0.01,
            ))
        db_session.commit()

        result = PatrolService.get_spc({
            "item": "外徑", "pos": "前段", "mat": "6061", "spec": "10*1*100",
        })

        assert result["schema_version"] == "2026.2"
        assert result["charts"]["chart_type"] == "xbar_r"
        assert result["avgs"] == result["charts"]["location"]["values"]
        assert result["r_ucls"] == result["charts"]["variation"]["ucl"]
        assert result["process_capability"] == result["capability"]
        assert result["applicability"]["applicable"] is True
        assert len(result['avgs']) == 5


def test_get_spc_does_not_apply_legacy_frozen_limits(app, db_session):
    """舊界限資料僅供追溯，不得覆蓋 2026 共用引擎的即時計算。"""
    with app.app_context():
        # 廠商公差：外徑標準值 10.0，公差 ±0.5（雙邊規格，允許 9.5–10.5）
        vt_main = VendorToleranceMain(material='6061', spec='10*2')
        db_session.add(vt_main)
        db_session.flush()
        db_session.add(VendorToleranceDetail(
            main_id=vt_main.id, item='外徑',
            std_val=10.0, tolerance_min=0.5, tolerance_max=0.5
        ))

        rng = np.random.default_rng(2026)
        subgroup_means = rng.normal(10.0, 0.15, 30)
        for i, subgroup_mean in enumerate(subgroup_means):
            patrol = PatrolMain(date=date(2026, 1, i + 1), material='6061', spec='10*2')
            db_session.add(patrol)
            db_session.flush()
            db_session.add(PatrolDetail(
                main_id=patrol.id, group=1, item='外徑', position='前段',
                min_val=float(subgroup_mean - 0.1), max_val=float(subgroup_mean + 0.1)
            ))
        db_session.commit()

        result = PatrolService.get_spc({'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'})
        assert result['limits_frozen'] is False

        # 每組固定 2 筆量測值（max_val-min_val 恆為 0.2），即時重新計算的
        # r_cl 恰為 0.2、avg_n 必為 2；凍結時刻意將 r_cl 也設為 0.2（與即時
        # 重算值相同，排除 r_cl 差異的干擾），僅 avg_n 改為 5，
        # 讓兩者的 d2（SPC_CONSTANTS[2][3]=1.128 vs [5][3]=2.326）成為
        # sigma_within=r_cl/d2 唯一的變因，確保下方斷言真正隔離並驗證
        # d2 覆蓋邏輯本身，而非被 r_cl 的差異所混淆
        key = {"material": "6061", "spec": "10*2", "item": "外徑", "position": "前段"}
        from backend.models import SpcControlLimit
        db_session.add(SpcControlLimit(
            source="patrol", vendor="", material=key["material"],
            spec=key["spec"], field=key["item"], position=key["position"],
            x_cl=99.0, x_ucl=100.0, x_lcl=98.0,
            r_cl=0.2, r_ucl=2.0, r_lcl=0, avg_n=5,
        ))
        db_session.commit()

        frozen_result = PatrolService.get_spc({'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'})
        assert frozen_result['limits_frozen'] is False
        assert frozen_result['x_cl'] != pytest.approx(99.0)

        skip_result = PatrolService.get_spc(
            {'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'},
            skip_frozen_limits=True,
        )
        assert skip_result['x_cl'] == pytest.approx(frozen_result['x_cl'])
        assert skip_result['process_capability'] == frozen_result['process_capability']


def test_get_spc_null_value_and_excluded_row_does_not_double_count(app, db_session):
    """量測明細無量測值且同時標示離群時，excluded_count 不應計入該列
    （刻意設計，非疏漏：此列本來就不會被計入統計，見 patrol_service.get_spc 註解）"""
    with app.app_context():
        patrol = PatrolMain(date=date(2026, 1, 1), material='6061', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        detail = PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=None, max_val=None
        )
        db_session.add(detail)
        db_session.commit()

        PatrolService.set_patrol_detail_exclusion(detail.id, excluded=True, reason='資料缺失')

        result = PatrolService.get_spc({'item': '外徑', 'pos': '前段', 'mat': '6061', 'spec': '10*2'})
        assert result['excluded_count'] == 0
        assert result['avgs'] == []


def test_get_live_limits_not_found_without_active_limit(app, db_session):
    """該製程流尚未有生效核准界限時，回傳 found=False，不擅自估算界限"""
    with app.app_context():
        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '外徑', 'pos': '前段',
        })
        assert result == {'found': False}


def _approved_patrol_limit(db_session, *, mat, spec, item, pos, scale='original', op_id=None, cust_id=None):
    """建立一組生效中的巡檢管制界限（比照 approve_study 產出的資料形狀）。

    scale 於建立當下即決定，不可事後修改：SpcLimitVersion.limits 屬 SPC
    不可變證據，ORM 層的 before_update 事件會擋下原地修改（見
    backend/models.py 的 _block_spc_immutable_update / _SPC_MUTABLE_FIELDS）。
    """
    filters = {
        'm_id': None, 'op_id': op_id, 'cust_id': cust_id,
        'mat': mat, 'spec': spec, 'item': item, 'pos': pos,
        's_date': '', 'e_date': '',
    }
    stream = canonical_process_stream('patrol', filters)
    study = SpcStudy(
        source='patrol', study_type='ongoing', analysis_family='variable',
        process_stream_key=stream.key, characteristic=item, filters={},
        status='active',
    )
    db_session.add(study)
    db_session.flush()
    version = SpcStudyVersion(
        study_id=study.id, version_no=1, method_version='2026.2',
        analysis_options={}, specification_snapshot={}, chart_result={},
        stability_result={}, distribution_result={}, capability_result={},
        applicability_result={}, time_model_result={}, status='active',
    )
    db_session.add(version)
    db_session.flush()
    limit = SpcLimitVersion(
        study_version_id=version.id, analysis_family='variable',
        process_stream_key=stream.key, characteristic=item, revision=1,
        chart_type='xbar_r',
        limits={
            'location': {'cl': 85.0, 'ucl': 85.6, 'lcl': 84.4},
            'variation': {'cl': 0.3, 'ucl': 0.7, 'lcl': 0.0},
            'subgroup_sizes': [2], 'scale': scale,
        },
        status='active',
    )
    db_session.add(limit)
    db_session.commit()
    return limit


def test_get_live_limits_found_returns_limits_and_recent_values(app, db_session):
    """有生效核准界限時，回傳巢狀界限攤平後的數值與最近歷史 min/max 配對"""
    with app.app_context():
        _approved_patrol_limit(db_session, mat='SUS304', spec='10*2', item='外徑', pos='前段')

        patrol = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*2')
        db_session.add(patrol)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol.id, group=1, item='外徑', position='前段',
            min_val=84.9, max_val=85.3,
        ))
        db_session.commit()

        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '外徑', 'pos': '前段',
        })

        assert result['found'] is True
        assert result['x_cl'] == 85.0
        assert result['x_ucl'] == 85.6
        assert result['x_lcl'] == 84.4
        assert result['r_cl'] == 0.3
        assert result['r_ucl'] == 0.7
        assert result['recent_values'] == [{'min': 84.9, 'max': 85.3}]


def test_get_live_limits_transformed_scale_not_supported(app, db_session):
    """轉換尺度界限不支援即時比對，回傳 found=False 而非套用錯誤尺度"""
    with app.app_context():
        _approved_patrol_limit(
            db_session, mat='SUS304', spec='10*2', item='厚度', pos='前段',
            scale='transformed',
        )

        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '厚度', 'pos': '前段',
        })

        assert result == {'found': False, 'reason': 'transformed_scale_unsupported'}


def test_get_live_limits_excludes_main_id_when_editing(app, db_session):
    """編輯既有記錄時排除自己，避免歷史序列納入編輯前的舊值"""
    with app.app_context():
        _approved_patrol_limit(db_session, mat='SUS304', spec='10*2', item='外徑', pos='前段')

        editing = PatrolMain(date=date(2026, 1, 1), material='SUS304', spec='10*2')
        db_session.add(editing)
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=editing.id, group=1, item='外徑', position='前段',
            min_val=99.0, max_val=99.0,
        ))
        db_session.commit()

        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '外徑', 'pos': '前段',
            'exclude_main_id': editing.id,
        })

        assert result['recent_values'] == []


def test_get_live_limits_recent_values_truncates_to_last_14(app, db_session):
    """歷史子組超過 14 筆時，recent_values 只保留最新的 14 筆（非最舊的 14 筆）
    以 min_val/max_val 與日期序號綁定（第 i 天 → min=i, max=i+0.1），
    確保能明確驗證「保留哪 14 筆」而非只驗證數量。
    """
    with app.app_context():
        _approved_patrol_limit(db_session, mat='SUS304', spec='10*2', item='外徑', pos='前段')

        for i in range(1, 17):  # 16 筆，日期 2026-01-01 ~ 2026-01-16
            patrol = PatrolMain(date=date(2026, 1, i), material='SUS304', spec='10*2')
            db_session.add(patrol)
            db_session.flush()
            db_session.add(PatrolDetail(
                main_id=patrol.id, group=1, item='外徑', position='前段',
                min_val=float(i), max_val=float(i) + 0.1,
            ))
        db_session.commit()

        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '外徑', 'pos': '前段',
        })

        recent_values = result['recent_values']
        assert len(recent_values) == 14
        # 最舊 2 筆（第 1、2 天）應被捨棄；保留的第一筆為第 3 天（3rd-oldest）
        assert recent_values[0] == {'min': pytest.approx(3.0), 'max': pytest.approx(3.1)}
        # 保留的最後一筆為最新（第 16 天）
        assert recent_values[-1] == {'min': pytest.approx(16.0), 'max': pytest.approx(16.1)}


def test_get_live_limits_recent_values_scoped_to_operator(app, db_session):
    """核准界限限定特定主機手時，recent_values 不應納入其他主機手的歷史子組

    製程流識別（canonical_process_stream）已把 op_id/cust_id 納入界限查找，
    但 recent_values 的歷史序列查詢先前漏了這兩個篩選條件，導致同機台/
    材質/規格/項目/位置但不同主機手的資料也被算進趨勢判讀，產生失真的
    即時提示。
    """
    with app.app_context():
        op_a = Operator(name='主機手甲')
        op_b = Operator(name='主機手乙')
        db_session.add_all([op_a, op_b])
        db_session.flush()

        # 核准界限限定 op_a
        _approved_patrol_limit(
            db_session, mat='SUS304', spec='10*2', item='外徑', pos='前段',
            op_id=op_a.id,
        )

        patrol_a = PatrolMain(
            date=date(2026, 1, 1), material='SUS304', spec='10*2',
            operator_id=op_a.id,
        )
        patrol_b = PatrolMain(
            date=date(2026, 1, 2), material='SUS304', spec='10*2',
            operator_id=op_b.id,
        )
        db_session.add_all([patrol_a, patrol_b])
        db_session.flush()
        db_session.add(PatrolDetail(
            main_id=patrol_a.id, group=1, item='外徑', position='前段',
            min_val=84.9, max_val=85.3,
        ))
        db_session.add(PatrolDetail(
            main_id=patrol_b.id, group=1, item='外徑', position='前段',
            min_val=50.0, max_val=51.0,
        ))
        db_session.commit()

        result = PatrolService.get_live_limits({
            'mat': 'SUS304', 'spec': '10*2', 'item': '外徑', 'pos': '前段',
            'op_id': op_a.id,
        })

        assert result['found'] is True
        assert result['recent_values'] == [{'min': 84.9, 'max': 85.3}]


# ---------------------------------------------------------------------------
# 匯出：改為串流寫入前後的輸出快照（欄位順序為動態產生，最容易漂移）
# ---------------------------------------------------------------------------

def _seed_export_fixture(db_session):
    """三筆巡檢，分別帶不同的量測組，用來釘住動態欄位的產生順序。"""
    machine = Machine(name='M1 ')
    operator = Operator(name=' OP1')
    inspector = Inspector(name='I1')
    vendor = Vendor(name='客戶甲')
    db_session.add_all([machine, operator, inspector, vendor])
    db_session.flush()

    def make(day, groups, batch):
        patrol = PatrolMain(
            date=date(2026, 3, day), machine_id=machine.id, operator_id=operator.id,
            inspector_id=inspector.id, customer_id=vendor.id,
            material='6061', spec='10*2', batch_num=batch,
        )
        db_session.add(patrol)
        db_session.flush()
        for group in groups:
            db_session.add(PatrolDetail(
                main_id=patrol.id, group=group, item='外徑', position='前段',
                min_val=10.0 + group, max_val=10.5 + group,
            ))
        return patrol

    # id 由小到大建立；匯出以 id.desc() 排序，故實際輸出順序為 C → B → A
    make(1, [1], 'A')
    make(2, [2, 1], 'B')
    make(3, [], 'C')          # 無明細 → 落入「第1組」預設分支
    db_session.commit()


def _export_rows():
    from openpyxl import load_workbook

    sheet = load_workbook(PatrolService.export_excel({})).active
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def test_export_excel_column_layout_and_values(app, db_session):
    """匯出的表頭順序、固定欄位與動態量測欄位的值都必須穩定。"""
    with app.app_context():
        _seed_export_fixture(db_session)

        rows = _export_rows()
        header = rows[0]

        assert header[:9] == [
            '識別碼', '檢驗日期', '擠壓機編號', '員工姓名', '材質',
            '擠壓規格', '廠商名稱', '原料批號', '檢驗人員',
        ]
        # 動態欄位：先出現的組別排前面（第3筆無明細→第1組，第2筆→第1、2組）
        assert header[9] == '第1組外徑前段最小'
        assert '第2組外徑前段最小' in header
        assert header.index('第1組外徑前段最小') < header.index('第2組外徑前段最小')
        # 每組都展開 外徑/內徑/厚度 × 前段/中段/後段 × 最小/最大 = 18 欄
        assert len([h for h in header if h.startswith('第1組')]) == 18
        assert len([h for h in header if h.startswith('第2組')]) == 18

        assert len(rows) == 4                      # 表頭 + 3 筆
        # id.desc() → 批號 C、B、A
        batch_index = header.index('原料批號')
        assert [row[batch_index] for row in rows[1:]] == ['C', 'B', 'A']
        # 主檔欄位去除前後空白
        assert rows[1][header.index('擠壓機編號')] == 'M1'
        assert rows[1][header.index('員工姓名')] == 'OP1'
        assert rows[1][header.index('檢驗日期')] == '2026-03-03'

        g1_min = header.index('第1組外徑前段最小')
        g2_min = header.index('第2組外徑前段最小')
        # 第3筆（批號C）無明細
        assert rows[1][g1_min] in ('', None)
        # 第2筆（批號B）有第1、2組
        assert rows[2][g1_min] == 11.0
        assert rows[2][g2_min] == 12.0
        # 第1筆（批號A）只有第1組，第2組欄位留空
        assert rows[3][g1_min] == 11.0
        assert rows[3][g2_min] in ('', None)


def test_export_excel_with_no_data_still_writes_header(app, db_session):
    """無資料時仍須輸出固定表頭。"""
    with app.app_context():
        rows = _export_rows()

        assert rows[0][:9] == [
            '識別碼', '檢驗日期', '擠壓機編號', '員工姓名', '材質',
            '擠壓規格', '廠商名稱', '原料批號', '檢驗人員',
        ]
        assert len(rows) == 1
