import { describe, expect, it } from 'vitest';

import { addDays, followUpBadge, followUpDueError, localToday } from './capaFollowUp';

describe('capaFollowUp', () => {
    it('localToday 以本地日期輸出', () => {
        expect(localToday(new Date(2026, 11, 19, 23, 30))).toBe('2026-12-19');
    });

    it('addDays 跨月跨年', () => {
        expect(addDays('2026-12-19', 90)).toBe('2027-03-19');
        expect(addDays('2026-12-19', -19)).toBe('2026-11-30');
        expect(addDays('bad', 1)).toBe('');
    });

    it('追蹤日須晚於今天且在兩年內，空值不檢查', () => {
        expect(followUpDueError('', '2026-12-19')).toBeNull();
        expect(followUpDueError('2026-12-19', '2026-12-19')).toBe('效果追蹤日須晚於今天');
        expect(followUpDueError('2026-12-20', '2026-12-19')).toBeNull();
        expect(followUpDueError('2028-12-18', '2026-12-19')).toBeNull();   // 730 天（含 2028 閏日）
        expect(followUpDueError('2028-12-19', '2026-12-19')).toBe('效果追蹤日不可超過結案後兩年');
    });

    it('提示：逾期紅、7 天內黃、更晚灰', () => {
        expect(followUpBadge(null)).toBeNull();
        expect(followUpBadge(-3)).toEqual({ label: '追蹤逾期 3 天', variant: 'danger' });
        expect(followUpBadge(0)).toEqual({ label: '今天追蹤', variant: 'warning' });
        expect(followUpBadge(7)).toEqual({ label: '7 天後追蹤', variant: 'warning' });
        expect(followUpBadge(8)).toEqual({ label: '8 天後追蹤', variant: 'secondary' });
    });
});
