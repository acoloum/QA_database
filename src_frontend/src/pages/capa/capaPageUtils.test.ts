import { describe, expect, it } from 'vitest';

import {
  applyCapaFilters, clearCapaFilters, deadlineBadge, parseCapaOpenId, readCapaFilters,
} from './capaPageUtils';

describe('CAPA 列表篩選條件與網址參數', () => {
  it('讀取網址參數，頁碼不合法時視為第 1 頁', () => {
    const f = readCapaFilters(new URLSearchParams('q=大成&leader=me&overdue=1&page=0&rigor=完整8D'));
    expect(f).toMatchObject({ keyword: '大成', leader: 'me', overdue: true, page: 1, rigor: '完整8D', status: '' });
    expect(readCapaFilters(new URLSearchParams('page=5')).page).toBe(5);
  });

  it('改篩選條件回到第 1 頁、空值移除，不認得的參數保留', () => {
    const next = applyCapaFilters(new URLSearchParams('openId=9&page=3&status=進行中'),
      { status: '', severity: 'Major', overdue: true });
    expect(next.toString()).toBe(new URLSearchParams('openId=9&severity=Major&overdue=1').toString());
  });

  it('只換頁時保留其他條件；第 1 頁不寫入網址', () => {
    expect(applyCapaFilters(new URLSearchParams('status=已結案'), { page: 2 }).toString())
      .toBe('status=%E5%B7%B2%E7%B5%90%E6%A1%88&page=2');
    expect(applyCapaFilters(new URLSearchParams('page=2'), { page: 1 }).toString()).toBe('');
  });

  it('關鍵字保留原始輸入（含空白），只有空白時移除', () => {
    expect(applyCapaFilters(new URLSearchParams(), { keyword: '大成 ' }).get('q')).toBe('大成 ');
    expect(applyCapaFilters(new URLSearchParams('q=x'), { keyword: '  ' }).has('q')).toBe(false);
  });

  it('清除篩選只留下不認得的參數', () => {
    expect(clearCapaFilters(new URLSearchParams('q=a&leader=3&overdue=1&page=2&openId=4')).toString())
      .toBe('openId=4');
  });
});

describe('parseCapaOpenId', () => {
  it('parses valid editId and openId query params', () => {
    expect(parseCapaOpenId(new URLSearchParams('editId=12'))).toBe(12);
    expect(parseCapaOpenId(new URLSearchParams('openId=8'))).toBe(8);
  });

  it('rejects empty, zero, and invalid ids', () => {
    expect(parseCapaOpenId(new URLSearchParams('editId='))).toBeNull();
    expect(parseCapaOpenId(new URLSearchParams('editId=0'))).toBeNull();
    expect(parseCapaOpenId(new URLSearchParams('editId=abc'))).toBeNull();
  });
});

describe('deadlineBadge', () => {
  it('逾期顯示紅色天數，7 天內到期顯示黃色', () => {
    expect(deadlineBadge(-3)).toEqual({ label: '逾期 3 天', variant: 'danger' });
    expect(deadlineBadge(0)).toEqual({ label: '今天到期', variant: 'warning' });
    expect(deadlineBadge(7)).toEqual({ label: '剩 7 天', variant: 'warning' });
  });

  it('尚早、已結案或未設定不提示', () => {
    expect(deadlineBadge(8)).toBeNull();
    expect(deadlineBadge(null)).toBeNull();
    expect(deadlineBadge(undefined)).toBeNull();
  });
});
