import { describe, expect, it } from 'vitest';

import { EFFECTIVENESS_TEMPLATE, effectivenessFilled } from './capaEffectiveness';

describe('effectivenessFilled', () => {
    it('空白或只有範本標題視為未填', () => {
        expect(effectivenessFilled('')).toBe(false);
        expect(effectivenessFilled('  \n ')).toBe(false);
        expect(effectivenessFilled(null)).toBe(false);
        expect(effectivenessFilled(EFFECTIVENESS_TEMPLATE)).toBe(false);
    });

    it('任一行有內容即視為已填，自由文字也可', () => {
        expect(effectivenessFilled('追蹤期間／批數：5 批\n追蹤結果：\n是否再發生：')).toBe(true);
        expect(effectivenessFilled('追蹤三批無異常')).toBe(true);
    });
});
