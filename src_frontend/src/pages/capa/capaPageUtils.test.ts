import { describe, expect, it } from 'vitest';

import { deadlineBadge, parseCapaOpenId } from './capaPageUtils';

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
