import { describe, expect, it } from 'vitest';

import {
  buildLiveGroupSeries,
  buildPatrolPayload,
  buildPatrolUpdatePayload,
  calcPatrolLimits,
  evaluatePatrolLiveStability,
  isPatrolCellNG,
  isPatrolConcentricityNG,
  type PatrolDetailInput,
} from './patrolFormUtils';

const details: PatrolDetailInput[] = [
  { group: '第1組', pos: '前段', item: '厚度', min: '2.4', max: '3.0' },
  { group: '第1組', pos: '前段', item: '外徑', min: '84.9', max: '85.4' },
  { group: '第2組', pos: '中段', item: '外徑', min: '', max: '' },
];

describe('patrolFormUtils', () => {
  it('用擠壓規格解析值計算公差界限', () => {
    const limits = calcPatrolLimits(
      { 尺寸下限: null, 尺寸上限: null, 公差下限: -0.2, 公差上限: 0.2, 標準值: null },
      '厚度',
      { 外徑: 85, 厚度: 2.8 },
    );

    expect(limits).toEqual({ lsl: 2.5999999999999996, usl: 3 });
  });

  it('相對公差同列另填尺寸上限時，尺寸上限視為適用範圍，仍以標準值 ± 公差判定（巡檢 ID 2018）', () => {
    const tolerance = { 項目: '厚度', 位置: '', 尺寸下限: null, 尺寸上限: 4, 公差下限: -0.05, 公差上限: 0.15, 標準值: null, 單位: 'mm' };
    const limits = calcPatrolLimits(tolerance, '厚度', { 外徑: 62.5, 厚度: 2.3 });
    expect(limits.lsl).toBeCloseTo(2.25);
    expect(limits.usl).toBeCloseTo(2.45);

    const isNg = isPatrolCellNG({
      details: [{ group: '第1組', pos: '後段', item: '厚度', min: '2.18', max: '2.4' }],
      tolerances: [tolerance],
      specStdValues: { 外徑: 62.5, 厚度: 2.3 },
      group: '第1組',
      pos: '後段',
      item: '厚度',
      type: 'min',
    });
    expect(isNg).toBe(true);
  });

  it('只有尺寸上下限、或算不出標準值時，以尺寸上下限為界限', () => {
    expect(calcPatrolLimits(
      { 尺寸下限: 85, 尺寸上限: 86, 公差下限: null, 公差上限: null, 標準值: null }, '外徑', { 外徑: 85.5 },
    )).toEqual({ lsl: 85, usl: 86 });
    expect(calcPatrolLimits(
      { 尺寸下限: null, 尺寸上限: 4, 公差下限: -0.05, 公差上限: 0.15, 標準值: null }, '厚度', {},
    )).toEqual({ lsl: null, usl: 4 });
  });

  it('判斷巡檢單格量測值是否超出界限', () => {
    const isNg = isPatrolCellNG({
      details,
      tolerances: [{ 項目: '外徑', 位置: '', 尺寸下限: 85, 尺寸上限: 86, 公差下限: null, 公差上限: null, 標準值: null, 單位: 'mm' }],
      specStdValues: {},
      group: '第1組',
      pos: '前段',
      item: '外徑',
      type: 'min',
    });

    expect(isNg).toBe(true);
  });

  it('巡檢單格 NG 判斷不使用部分非法數字的截斷結果', () => {
    const isNg = isPatrolCellNG({
      details: [{ group: '第1組', pos: '前段', item: '外徑', min: '84.9abc', max: '' }],
      tolerances: [{ 項目: '外徑', 位置: '', 尺寸下限: 85, 尺寸上限: 86, 公差下限: null, 公差上限: null, 標準值: null, 單位: 'mm' }],
      specStdValues: {},
      group: '第1組',
      pos: '前段',
      item: '外徑',
      type: 'min',
    });

    expect(isNg).toBe(false);
  });

  it('用厚度最大最小差判斷同心度 NG', () => {
    const isNg = isPatrolConcentricityNG({
      details,
      tolerances: [{ 項目: '同心度', 位置: '', 尺寸下限: null, 尺寸上限: null, 公差下限: 0, 公差上限: 0.4, 標準值: null, 單位: 'mm' }],
      specStdValues: {},
      group: '第1組',
      pos: '前段',
    });

    expect(isNg).toBe(true);
  });

  it('同心度 NG 判斷遇到非法厚度值時不使用截斷結果', () => {
    const isNg = isPatrolConcentricityNG({
      details: [
        { group: '第1組', pos: '前段', item: '厚度', min: '2.4abc', max: '3.0' },
      ],
      tolerances: [{ 項目: '同心度', 位置: '', 尺寸下限: null, 尺寸上限: null, 公差下限: 0, 公差上限: 0.4, 標準值: null, 單位: 'mm' }],
      specStdValues: {},
      group: '第1組',
      pos: '前段',
    });

    expect(isNg).toBe(false);
  });

  it('只把有輸入 min 或 max 的明細組成 payload', () => {
    const payload = buildPatrolPayload({
      editId: 12,
      date: '2026-06-20',
      machine: 'M1',
      operator: 'O1',
      inspector: 'I1',
      customer: 'C1',
      material: 'A6061',
      batch: 'B1',
      spec: '85*2.8',
      details,
    });

    expect(payload).toMatchObject({
      id: 12,
      檢驗日期: '2026-06-20',
      機台: 'M1',
      主機手: 'O1',
      檢驗人員: 'I1',
    });
    expect(payload.details).toEqual([
      { group: '第1組', item: '厚度', pos: '前段', min: 2.4, max: 3 },
      { group: '第1組', item: '外徑', pos: '前段', min: 84.9, max: 85.4 },
    ]);
  });

  it('巡檢明細非法數值轉為 null 且保留 0', () => {
    const payload = buildPatrolPayload({
      editId: null,
      date: '2026-06-20',
      machine: 'M1',
      operator: 'O1',
      inspector: 'I1',
      customer: 'C1',
      material: 'A6061',
      batch: 'B1',
      spec: '85*2.8',
      details: [
        { group: '第1組', pos: '前段', item: '外徑', min: 'abc', max: '0' },
      ],
    });

    expect(payload.details).toEqual([
      { group: '第1組', item: '外徑', pos: '前段', min: null, max: 0 },
    ]);
  });

  it('更新 payload 使用後端巡檢更新需要的 id 欄位', () => {
    const payload = buildPatrolUpdatePayload({
      editId: 12,
      date: '2026-06-20',
      machine: 'M1',
      operator: 'O1',
      inspector: 'I1',
      customer: 'C1',
      material: 'A6061',
      batch: 'B1',
      spec: '85*2.8',
      details,
    });

    expect(payload.id).toBe(12);
    expect(payload).not.toHaveProperty('識別碼');
    expect(payload.details).toHaveLength(2);
  });

  it('組裝即時序列：歷史值 + 本次表單已填完整（min 與 max 皆有值）的組別，依組別順序排列', () => {
    const liveDetails: PatrolDetailInput[] = [
      { group: '第1組', pos: '前段', item: '外徑', min: '85.0', max: '85.4' },
      { group: '第2組', pos: '前段', item: '外徑', min: '85.1', max: '' }, // 尚未填完整，排除
      { group: '第2組', pos: '中段', item: '外徑', min: '90', max: '90' }, // 不同 position，排除
    ];

    const series = buildLiveGroupSeries({
      recentValues: [{ min: 84.8, max: 85.2 }],
      details: liveDetails,
      pos: '前段',
      item: '外徑',
      groupCount: 2,
    });

    expect(series.means).toEqual([85.0, 85.2]);
    expect(series.ranges).toEqual([0.4, 0.4]);
  });

  it('即時穩定性判讀：組合序列違反規則時回傳對應圖別的提示', () => {
    const result = evaluatePatrolLiveStability({
      means: [85, 85.1, 85.2, 85.3, 85.4, 85.5],
      ranges: [0.2, 0.2, 0.2, 0.2, 0.2, 0.2],
      xCl: 85, xUcl: 86, xLcl: 84,
      rCl: 0.3, rUcl: 0.7, rLcl: 0,
    });

    expect(result).not.toBeNull();
    expect(result?.chartKind).toBe('location');
    expect(result?.hint).toContain('模具間隙');
  });

  it('即時穩定性判讀：僅變異序列違反規則時回傳變異圖提示', () => {
    const result = evaluatePatrolLiveStability({
      means: [85, 85, 85, 85, 85, 85],
      ranges: [0.2, 0.2, 0.2, 0.2, 0.2, 0.9], // 最後一筆超出 rUcl
      xCl: 85, xUcl: 86, xLcl: 84,
      rCl: 0.3, rUcl: 0.7, rLcl: 0,
    });

    expect(result).not.toBeNull();
    expect(result?.chartKind).toBe('variation');
    expect(result?.hint).toBe('量測值波動變大，較可能是設備穩定度或原料問題，非模具位置問題');
  });

  it('即時穩定性判讀：序列在界限內時回傳 null（不示警）', () => {
    const result = evaluatePatrolLiveStability({
      means: [85, 85, 85, 85, 85, 85],
      ranges: [0.2, 0.2, 0.2, 0.2, 0.2, 0.2],
      xCl: 85, xUcl: 86, xLcl: 84,
      rCl: 0.3, rUcl: 0.7, rLcl: 0,
    });

    expect(result).toBeNull();
  });
});
