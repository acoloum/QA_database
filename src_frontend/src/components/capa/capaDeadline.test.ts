import { describe, expect, it } from 'vitest';

import { targetDeadline } from './capaDeadline';

describe('targetDeadline', () => {
    it('依嚴重度自開立日起算天數，跨月跨年正確', () => {
        expect(targetDeadline('2026-12-01T09:30:00', 'Critical')).toBe('2026-12-15');
        expect(targetDeadline('2026-12-01', 'Major')).toBe('2026-12-31');
        expect(targetDeadline('2026-12-01', 'Minor')).toBe('2027-01-15');
    });

    it('嚴重度未知或日期缺漏時回傳空字串', () => {
        expect(targetDeadline('2026-12-01', '')).toBe('');
        expect(targetDeadline(undefined, 'Major')).toBe('');
        expect(targetDeadline('不是日期', 'Major')).toBe('');
    });
});
