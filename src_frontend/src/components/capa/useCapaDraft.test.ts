import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { ApiError } from '../../services/apiError';
import type { CAPADetail } from '../../types';
import { createCapaDraft } from './capaDraft';
import { conflictDetails, mergeDraft, useCapaDraft } from './useCapaDraft';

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
  section_versions: { D2: 'd2-v1', D4: 'd4-v1' },
} as unknown as CAPADetail;

const conflict = (version: string) => new ApiError({
  message: '「D2 問題描述」已被編輯者乙修改', status: 409, code: 'CONFLICT',
  details: { section: 'D2', current_version: version, last_editor: '編輯者乙', last_edited_at: '12/20 14:32' },
});

describe('conflictDetails', () => {
  it('只從分頁衝突錯誤取出最新指紋與最後修改者', () => {
    expect(conflictDetails(conflict('d2-v9'))).toEqual({ version: 'd2-v9', editor: '編輯者乙', at: '12/20 14:32' });
    expect(conflictDetails(new ApiError({ message: 'x', code: 'VALIDATION_ERROR' }))).toBeNull();
    expect(conflictDetails(new Error('x'))).toBeNull();
  });
});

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

  it('儲存時帶上載入當下的分頁指紋', async () => {
    const { result, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    act(() => result.current.saveD2());

    expect(onUpdateStep).toHaveBeenCalledWith(1, expect.objectContaining({ step: 'D2', base_version: 'd2-v1' }));
  });

  it('編輯中的分頁被他人改過時，重新載入後仍帶舊指紋，讓後端擋下', async () => {
    const { result, rerender, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));
    act(() => result.current.setD2What('甲的描述'));

    // 別人存了 D2 與 D4；畫面重新查詢
    rerender({ current: {
      ...baseCapa, D2_where: '二廠', D4_root_cause: '乙的真因',
      section_versions: { D2: 'd2-v2', D4: 'd4-v2' },
    } as CAPADetail });
    await waitFor(() => expect(result.current.d4RootCause).toBe('乙的真因'));

    act(() => result.current.saveD2());
    expect(onUpdateStep).toHaveBeenLastCalledWith(1, expect.objectContaining({ base_version: 'd2-v1' }));
    // 沒在編輯的分頁改用新指紋
    act(() => result.current.saveD4());
    expect(onUpdateStep).toHaveBeenLastCalledWith(1, expect.objectContaining({ base_version: 'd4-v2' }));
  });

  it('自己儲存成功、重新載入後改用新指紋', async () => {
    const { result, rerender, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));
    act(() => result.current.setD2What('甲的描述'));

    rerender({ current: {
      ...baseCapa, D2_what: '甲的描述', section_versions: { D2: 'd2-v2', D4: 'd4-v1' },
    } as CAPADetail });
    await waitFor(() => expect(result.current.stepDirty(2)).toBe(false));

    act(() => result.current.saveD2());
    expect(onUpdateStep).toHaveBeenLastCalledWith(1, expect.objectContaining({ base_version: 'd2-v2' }));
  });

  it('儲存被拒（已被他人修改）後改用最新指紋，再存一次即可', async () => {
    const { result, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));
    act(() => result.current.setD2What('甲的描述'));
    onUpdateStep.mockRejectedValueOnce(conflict('d2-v9'));

    await act(async () => { result.current.saveD2(); });
    act(() => result.current.saveD2());

    expect(onUpdateStep).toHaveBeenLastCalledWith(1, expect.objectContaining({
      D2_what: '甲的描述', base_version: 'd2-v9',
    }));
  });

  it('儲存被拒後列出兩人都改過的欄位，可改用對方內容，存檔成功後提示消失', async () => {
    const { result, rerender, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));
    act(() => result.current.setD2What('甲的描述'));
    onUpdateStep.mockRejectedValueOnce(conflict('d2-v9'));

    await act(async () => { result.current.saveD2(); });
    // 重新載入：乙改了 What
    rerender({ current: {
      ...baseCapa, D2_what: '乙的描述', section_versions: { D2: 'd2-v9', D4: 'd4-v1' },
    } as CAPADetail });
    await waitFor(() => expect(result.current.sectionConflict('D2')?.fields).toHaveLength(1));

    const view = result.current.sectionConflict('D2');
    expect(view).toMatchObject({ editor: '編輯者乙', at: '12/20 14:32' });
    expect(view?.fields[0]).toMatchObject({ key: 'd2What', theirs: '乙的描述' });
    expect(result.current.d2What).toBe('甲的描述');
    expect(result.current.sectionConflict('D4')).toBeNull();

    act(() => result.current.applyTheirs('d2What'));
    expect(result.current.d2What).toBe('乙的描述');
    expect(result.current.sectionConflict('D2')?.fields).toEqual([]);

    onUpdateStep.mockResolvedValueOnce(undefined);
    await act(async () => { result.current.saveD2(); });
    expect(result.current.sectionConflict('D2')).toBeNull();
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

  // 後端 JSON 回應的物件鍵依字母排序，與畫面填寫的順序不同
  it('儲存魚骨圖後，伺服器回傳的鍵順序不同也不會標示未儲存，並改用新指紋', async () => {
    const { result, rerender, onUpdateStep } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    act(() => {
      result.current.setD4Tool('fishbone');
      result.current.setD4Fishbone({ man: ['未落實'], method: ['無規定'], material: ['黏鋁'] });
    });
    expect(result.current.stepDirty(4)).toBe(true);

    rerender({ current: {
      ...baseCapa, D4_tool: 'fishbone',
      D4_fishbone: { man: ['未落實'], material: ['黏鋁'], method: ['無規定'] },
      section_versions: { D2: 'd2-v1', D4: 'd4-v2' },
    } as unknown as CAPADetail });
    await waitFor(() => expect(result.current.stepDirty(4)).toBe(false));
    expect(result.current.hasUnsavedChanges).toBe(false);

    // 沿用舊指紋會讓下一次儲存被誤判為「已被他人修改」
    act(() => result.current.saveD4());
    expect(onUpdateStep).toHaveBeenLastCalledWith(1, expect.objectContaining({ base_version: 'd4-v2' }));

    // 原因的內容或先後順序改變仍算修改
    act(() => result.current.setD4Fishbone({ man: ['未落實', '新增原因'], method: ['無規定'], material: ['黏鋁'] }));
    expect(result.current.stepDirty(4)).toBe(true);
  });

  it('儲存 5 Why 與橫展項目後，伺服器回傳的鍵順序不同也不會標示未儲存', async () => {
    const { result, rerender } = setup(baseCapa);
    await waitFor(() => expect(result.current.d2What).toBe('外徑超差'));

    act(() => {
      result.current.setD4FiveWhy([{ why: '為何超差', answer: '刀具磨耗' }]);
      result.current.toggleD7(0, true);
    });
    expect(result.current.stepDirty(4)).toBe(true);
    expect(result.current.stepDirty(7)).toBe(true);

    const sortKeys = (o: object) => Object.fromEntries(Object.entries(o).sort(([a], [b]) => a.localeCompare(b)));
    rerender({ current: {
      ...baseCapa, D4_tool: '5why',
      D4_five_why: [{ answer: '刀具磨耗', why: '為何超差' }],
      D7_actions: result.current.d7Actions.map(sortKeys),
    } as unknown as CAPADetail });
    await waitFor(() => expect(result.current.stepDirty(4)).toBe(false));
    expect(result.current.stepDirty(7)).toBe(false);
  });
});
