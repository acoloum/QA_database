import { describe, expect, it } from 'vitest';

import { sameValue } from './sameValue';

describe('sameValue', () => {
  it('物件鍵順序不同視為相同，巢狀物件亦然', () => {
    expect(sameValue({ man: ['a'], method: ['b'] }, { method: ['b'], man: ['a'] })).toBe(true);
    expect(sameValue([{ why: 'x', answer: 'y' }], [{ answer: 'y', why: 'x' }])).toBe(true);
  });

  it('內容或陣列順序不同視為不同', () => {
    expect(sameValue({ man: ['a'] }, { man: ['b'] })).toBe(false);
    expect(sameValue(['a', 'b'], ['b', 'a'])).toBe(false);
    expect(sameValue(null, '')).toBe(false);
  });
});
