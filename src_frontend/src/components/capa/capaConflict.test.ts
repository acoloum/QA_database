import { describe, expect, it } from 'vitest';

import type { CAPADetail } from '../../types';
import { createCapaDraft } from './capaDraft';
import { conflictFields, formatTheirs } from './capaConflict';

const base = createCapaDraft({
    id: 1, no: 'CAPA-1', source_type: 'ncmr', source_id: 1, source_info: {}, rigor: '完整8D', status: '進行中',
    D2_what: '外徑超差', D2_where: '一廠', D2_when: '', progress: { step_status: {} },
} as unknown as CAPADetail);

describe('conflictFields', () => {
    it('只列出對方改過、且畫面上不是對方內容的欄位', () => {
        // 對方改了 What 與 Where；自己改了 What 與 When；Where 重新載入時已換成對方的值
        const latest = { ...base, d2What: '內徑超差', d2Where: '二廠' };
        const draft = { ...base, d2What: '真圓度超差', d2Where: '二廠', d2When: '12/1' };

        const fields = conflictFields({ section: 'D2', editor: '乙', at: null, base }, draft, latest);

        expect(fields).toEqual([{ key: 'd2What', label: 'What（是什麼）', theirs: '內徑超差' }]);
    });

    it('改用對方的內容後就不再列出', () => {
        const latest = { ...base, d2What: '內徑超差' };

        expect(conflictFields({ section: 'D2', editor: '乙', at: null, base }, latest, latest)).toEqual([]);
    });
});

describe('formatTheirs', () => {
    const name = (id: number) => ({ 3: '王小明', 7: '陳大華' } as Record<number, string>)[id] ?? `人員 ${id}`;

    it('人員代號換成姓名', () => {
        expect(formatTheirs('d1Leader', 3, name)).toBe('王小明');
        expect(formatTheirs('d1Members', [3, 7], name)).toBe('王小明、陳大華');
        expect(formatTheirs('d1Leader', '', name)).toBe('（空白）');
    });

    it('清單與勾選欄位改成摘要', () => {
        expect(formatTheirs('d3Containment', [
            { location: '客戶端', suspect: '100', inspected: '40', ng: '2', disposition: '退回' },
            { location: '在途', suspect: '', inspected: '', ng: '', disposition: '' },
        ], name)).toBe('客戶端 可疑 100／已檢 40／不良 2（退回）');
        expect(formatTheirs('d6Verified', true, name)).toBe('是');
        expect(formatTheirs('d7Actions', [{ checked: true }, { checked: false }], name)).toBe('已勾選 1 項');
        expect(formatTheirs('d2What', '   ', name)).toBe('（空白）');
    });

    it('過長的文字截斷', () => {
        expect(formatTheirs('d2What', 'x'.repeat(200), name)).toBe(`${'x'.repeat(120)}…`);
    });
});
