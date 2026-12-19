import type { CAPAContainmentRow } from '../../types';

/** D3 圍堵數量表的草稿列：數量以字串保存，方便輸入框編輯 */
export interface ContainmentDraftRow {
    location: string;
    suspect: string;
    inspected: string;
    ng: string;
    disposition: string;
}

/** 送出時的數量：空白為 null，其餘原樣交由後端驗證 */
export interface ContainmentPayloadRow {
    location: string;
    suspect_qty: string | null;
    inspected_qty: string | null;
    ng_qty: string | null;
    disposition: string;
}

/** 預設列出的圍堵地點；未填數量的列不會被儲存 */
export const DEFAULT_CONTAINMENT_LOCATIONS = ['廠內庫存', '在製品', '在途', '客戶端'];

const blankRow = (location: string): ContainmentDraftRow => ({
    location, suspect: '', inspected: '', ng: '', disposition: '',
});

const qtyText = (value: number | null | undefined) => (value == null ? '' : String(value));

/** 已儲存的列加上尚未出現的預設地點 */
export const toContainmentDraft = (rows: CAPAContainmentRow[] | null | undefined): ContainmentDraftRow[] => {
    const saved = (rows ?? []).map(r => ({
        location: r.location ?? '',
        suspect: qtyText(r.suspect_qty),
        inspected: qtyText(r.inspected_qty),
        ng: qtyText(r.ng_qty),
        disposition: r.disposition ?? '',
    }));
    const used = new Set(saved.map(r => r.location));
    return [...saved, ...DEFAULT_CONTAINMENT_LOCATIONS.filter(l => !used.has(l)).map(blankRow)];
};

const qtyPayload = (value: string) => (value.trim() === '' ? null : value.trim());

const isBlankRow = (r: ContainmentDraftRow) =>
    [r.suspect, r.inspected, r.ng, r.disposition].every(v => v.trim() === '');

/**
 * 送出內容只含有數量或處置的列（與後端儲存規則一致）。
 * 未儲存比對也用這份內容，預設空白地點的增減或順序不會被誤判為修改。
 */
export const toContainmentPayload = (rows: ContainmentDraftRow[]): ContainmentPayloadRow[] =>
    rows.filter(r => !isBlankRow(r)).map(r => ({
        location: r.location.trim(),
        suspect_qty: qtyPayload(r.suspect),
        inspected_qty: qtyPayload(r.inspected),
        ng_qty: qtyPayload(r.ng),
        disposition: r.disposition.trim(),
    }));

export const newContainmentRow = () => blankRow('');

export const hasContainmentData = (rows: ContainmentDraftRow[]) => rows.some(r => !isBlankRow(r));

const toNumber = (value: string) => {
    const n = Number(value);
    return value.trim() !== '' && Number.isFinite(n) ? n : 0;
};

/** 已檢與不良合計；不良率以已檢數量為分母 */
export const containmentTotals = (rows: ContainmentDraftRow[]) => {
    const inspected = rows.reduce((sum, r) => sum + toNumber(r.inspected), 0);
    const ng = rows.reduce((sum, r) => sum + toNumber(r.ng), 0);
    return { inspected, ng, rate: inspected > 0 ? (ng / inspected) * 100 : null };
};
