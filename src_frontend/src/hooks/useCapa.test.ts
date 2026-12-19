import { describe, expect, it } from 'vitest';

import { reportFileName } from './useCapa';

describe('reportFileName', () => {
    it('以單號命名', () => {
        expect(reportFileName(5, 'CARA-CAR-202604-001', 'pdf')).toBe('8D_CARA-CAR-202604-001.pdf');
    });

    it('沒有單號時退回內部編號', () => {
        expect(reportFileName(5, null, 'xlsx')).toBe('8D_5.xlsx');
    });

    it('替換 Windows 檔名不允許的字元', () => {
        expect(reportFileName(5, 'A/B:C*D', 'pdf')).toBe('8D_A_B_C_D.pdf');
    });
});
