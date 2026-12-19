import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import type { CAPADetail } from '../../types';
import { createCapaDraft } from './capaDraft';
import { mergeDraft, useCapaDraft } from './useCapaDraft';

const baseCapa = {
  id: 1,
  no: 'CAPA-001',
  source_type: 'ncmr',
  source_id: 10,
  source_info: {},
  rigor: '完整8D',
  status: '進行中',
  D2_what: '外徑超差',
  D4_root_cause: '',
  progress: { total_steps: 9, completed_steps: 1, percent: 11, step_status: { '0': false, '2': true } },
} as unknown as CAPADetail;

describe('mergeDraft', () => {
  it('保留使用者改過的欄位，其餘採用伺服器新值，目前分頁不變', () => {
    const baseline = createCapaDraft(baseCapa);
    const draft = { ...baseline, activeTab: 'd4', d2What: '使用者修改中' };
    const next = createCapaDraft({ ...baseCapa, D4_root_cause: '已儲存的真因' } as CAPADetail);

    const merged = mergeDraft(draft, baseline, next);

    expect(merged.d2What).toBe('使用者修改中');
    expect(merged.d4RootCause).toBe('已儲存的真因');
    expect(merged.activeTab).toBe('d4');
  });
});

describe('useCapaDraft', () => {
  const setup = (capa: CAPADetail) => {
    const onUpdateStep = vi.fn();
    const hook = renderHook(
      ({ current }) => useCapaDraft({
        capa: current, capaId: current.id, isClosed: false, onUpdateStep, onCloseCapa: vi.fn(),
      }),
      { initialProps: { current: capa } },
    );
    return { ...hook, onUpdateStep };
  };

  it('標示未儲存的分頁，儲存某一步並重新載入後不會蓋掉其他分頁的修改', async () => {
    const { result, rerender } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));
    expect(result.current.hasUnsavedChanges).toBe(false);

    act(() => {
      result.current.setD2What('改過的問題描述');
      result.current.setD4RootCause('刀具磨耗');
      result.current.setActiveTab('d4');
    });
    expect(result.current.stepDirty(2)).toBe(true);
    expect(result.current.stepDirty(4)).toBe(true);
    expect(result.current.hasUnsavedChanges).toBe(true);
    expect(result.current.unsavedStepLabels).toEqual(['D2 問題描述', 'D4 根本原因']);

    // 只儲存 D4：伺服器回傳 D4 新值，D2 仍是舊值
    rerender({ current: { ...baseCapa, D4_root_cause: '刀具磨耗' } as CAPADetail });
    await waitFor(() => expect(result.current.stepDirty(4)).toBe(false));
    expect(result.current.d2What).toBe('改過的問題描述');
    expect(result.current.stepDirty(2)).toBe(true);
    expect(result.current.activeTab).toBe('d4');
  });

  it('儲存時帶上步驟代號，讓後端記錄已確認', async () => {
    const { result, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    act(() => result.current.saveD2());

    expect(onUpdateStep).toHaveBeenCalledWith(1, expect.objectContaining({ step: 'D2', D2_what: '外徑超差' }));
  });

  it('步驟完成狀態以後端的數字鍵判斷', async () => {
    const { result } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    expect(result.current.stepDone(2)).toBe(true);
    expect(result.current.stepDone(0)).toBe(false);
  });

  it('改嚴重度時，自動帶入的目標結案日跟著重算；手動改過的保留', async () => {
    const opened = { ...baseCapa, created_at: '2026-12-01T09:30:00', D0_severity: 'Minor', D0_deadline: '2027-01-15' } as CAPADetail;
    const { result } = setup(opened);
    await waitFor(() => expect(result.current.d0Deadline).toBe('2027-01-15'));

    act(() => result.current.handleSeverityChange('Critical'));
    expect(result.current.d0Deadline).toBe('2026-12-15');

    act(() => result.current.setD0Deadline('2026-12-20'));
    act(() => result.current.handleSeverityChange('Major'));
    expect(result.current.d0Deadline).toBe('2026-12-20');
  });

  it('目標結案日空白時，選嚴重度即帶入', async () => {
    const opened = { ...baseCapa, created_at: '2026-12-01T09:30:00', D0_severity: null, D0_deadline: null } as unknown as CAPADetail;
    const { result } = setup(opened);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    act(() => result.current.handleSeverityChange('Major'));
    expect(result.current.d0Deadline).toBe('2026-12-31');
  });

  it('儲存圍堵數量後，伺服器回傳的列順序不同也不會標示未儲存', async () => {
    const { result, rerender } = setup(baseCapa);
    await waitFor(() => expect(result.current.d3Containment).toHaveLength(4));

    act(() => {
      result.current.setD3Containment(result.current.d3Containment.map(r => (
        r.location === '客戶端' ? { ...r, inspected: '40', ng: '2' } : r
      )));
    });
    expect(result.current.stepDirty(3)).toBe(true);

    // 後端只回傳有數量的列，重新載入後「客戶端」排到最前面
    rerender({ current: { ...baseCapa, D3_containment: [
      { location: '客戶端', suspect_qty: null, inspected_qty: 40, ng_qty: 2, disposition: '' },
    ] } as CAPADetail });
    await waitFor(() => expect(result.current.stepDirty(3)).toBe(false));
    expect(result.current.hasUnsavedChanges).toBe(false);
  });
});
