import { describe, expect, it } from 'vitest';

import {
  containmentTotals,
  hasContainmentData,
  toContainmentDraft,
  toContainmentPayload,
} from './capaContainment';

describe('capaContainment', () => {
  it('已儲存的列在前，補上尚未出現的預設地點', () => {
    const rows = toContainmentDraft([
      { location: '客戶端', suspect_qty: 400, inspected_qty: 400, ng_qty: 4, disposition: '' },
    ]);

    expect(rows.map(r => r.location)).toEqual(['客戶端', '廠內庫存', '在製品', '在途']);
    expect(rows[0]).toMatchObject({ suspect: '400', inspected: '400', ng: '4' });
    expect(hasContainmentData(rows)).toBe(true);
    expect(hasContainmentData(toContainmentDraft(null))).toBe(false);
  });

  it('送出時空白數量轉為 null 並去除空白', () => {
    const [row] = toContainmentPayload([
      { location: ' 在途 ', suspect: '', inspected: ' 12 ', ng: '0', disposition: ' 攔回 ' },
    ]);

    expect(row).toEqual({ location: '在途', suspect_qty: null, inspected_qty: '12', ng_qty: '0', disposition: '攔回' });
  });

  it('合計已檢與不良數量，已檢為 0 時不計算不良率', () => {
    const rows = toContainmentDraft([
      { location: '廠內庫存', suspect_qty: 600, inspected_qty: 600, ng_qty: 60, disposition: '' },
      { location: '客戶端', suspect_qty: 400, inspected_qty: 400, ng_qty: 4, disposition: '' },
    ]);

    expect(containmentTotals(rows)).toEqual({ inspected: 1000, ng: 64, rate: 6.4 });
    expect(containmentTotals(toContainmentDraft([])).rate).toBeNull();
  });

  it('送出內容略過沒有數量與處置的列', () => {
    const rows = toContainmentDraft([]);
    expect(toContainmentPayload(rows)).toEqual([]);
    expect(toContainmentPayload([...rows, { location: '自訂', suspect: '', inspected: '', ng: '', disposition: '' }])).toEqual([]);
  });
});
