import { sameValue } from '../../utils/sameValue';
import type { CapaDraftState } from './capaDraft';
import { toContainmentPayload } from './capaContainment';

/** 草稿的分頁代號（與 useCapaDraft 的 DraftSection 相同） */
export type ConflictSection = 'D0' | 'D1' | 'D2' | 'D3' | 'D4' | 'D5' | 'D6' | 'D7' | 'D8' | 'basics';

type DraftKey = Exclude<keyof CapaDraftState, 'activeTab'>;

/** 各分頁包含的草稿欄位（與 sectionPayload 送出的欄位對應） */
export const SECTION_DRAFT_KEYS: Record<ConflictSection, DraftKey[]> = {
    basics: ['d0Severity', 'd0Rigor', 'd0Deadline', 'd1Leader'],
    D0: ['d0Symptom', 'd0Emergency', 'd0Criteria', 'd0Severity', 'd0Rigor', 'd0Deadline'],
    D1: ['d1Champion', 'd1Leader', 'd1Members'],
    D2: ['d2What', 'd2Where', 'd2When', 'd2Who', 'd2Why', 'd2How', 'd2HowMany'],
    D3: ['d3NotRequired', 'd3Action', 'd3EffDate', 'd3Verif', 'd3Containment'],
    D4: ['d4Tool', 'd4FiveWhy', 'd4Fishbone', 'd4RootCause', 'd4EscapeCause'],
    D5: ['d5Action', 'd5EscapeAction', 'd5PlannedDate', 'd5VerifyPlan'],
    D6: ['d6ImplDate', 'd6Result', 'd6Verified', 'd6IcaStatus', 'd6IcaRemovedDate', 'd6IcaKeepReason'],
    D7: ['d7NotRequired', 'd7Actions'],
    D8: ['d8Confirm'],
};

const FIELD_LABELS: Record<DraftKey, string> = {
    d0Symptom: '症狀描述',
    d0Emergency: '緊急應對措施',
    d0Criteria: '判斷準則',
    d0Severity: '嚴重度',
    d0Rigor: '嚴格度',
    d0Deadline: '目標結案日',
    d1Champion: 'Champion（指導者）',
    d1Leader: '負責人',
    d1Members: '團隊成員',
    d2What: 'What（是什麼）',
    d2Where: 'Where（在哪裡）',
    d2When: 'When（何時）',
    d2Who: 'Who（誰）',
    d2Why: 'Why（為何是問題）',
    d2How: 'How（如何發現）',
    d2HowMany: 'How Many（數量）',
    d3NotRequired: '不需暫時對策',
    d3Action: '暫時對策內容',
    d3EffDate: '生效日期',
    d3Verif: '有效性驗證',
    d3Containment: '圍堵數量',
    d4Tool: '分析工具',
    d4FiveWhy: '5 Why',
    d4Fishbone: '魚骨圖',
    d4RootCause: '根本原因',
    d4EscapeCause: '流出原因',
    d5Action: '永久對策',
    d5EscapeAction: '永久對策（針對流出原因）',
    d5PlannedDate: '預計實施日',
    d5VerifyPlan: '驗證計畫',
    d6ImplDate: '實施日期',
    d6Result: '驗證結果',
    d6Verified: '驗證通過',
    d6IcaStatus: '暫時對策處置',
    d6IcaRemovedDate: '解除日期',
    d6IcaKeepReason: '保留原因',
    d7NotRequired: '無需橫向展開',
    d7Actions: '橫展項目',
    d8Confirm: '效果確認',
};

/** 儲存被拒時記下的資訊：誰改的、何時改的，以及開始編輯此分頁時的伺服器內容 */
export interface CapaConflict {
    section: ConflictSection;
    editor: string | null;
    at: string | null;
    base: CapaDraftState;
}

export interface ConflictField {
    key: DraftKey;
    label: string;
    /** 對方（伺服器最新）的值，可直接套回草稿 */
    theirs: CapaDraftState[DraftKey];
}

// 圍堵數量以送出內容比較，預設空白地點的增減或順序不算差異（與未儲存判斷一致）
const comparable = (key: DraftKey, value: unknown) =>
    key === 'd3Containment' ? toContainmentPayload(value as CapaDraftState['d3Containment']) : value;

const same = (key: DraftKey, a: unknown, b: unknown) => sameValue(comparable(key, a), comparable(key, b));

/**
 * 兩人都改過的欄位：對方改過（最新值與開始編輯時不同），而畫面上目前不是對方的內容。
 * 只有對方改、自己沒動的欄位，重新載入時已自動換成對方的內容，不會列出。
 */
export const conflictFields = (
    conflict: CapaConflict,
    draft: CapaDraftState,
    latest: CapaDraftState,
): ConflictField[] =>
    SECTION_DRAFT_KEYS[conflict.section]
        .filter(key => !same(key, latest[key], conflict.base[key]) && !same(key, draft[key], latest[key]))
        .map(key => ({ key, label: FIELD_LABELS[key], theirs: latest[key] }));

const MAX_TEXT = 120;
const clip = (text: string) => (text.length > MAX_TEXT ? `${text.slice(0, MAX_TEXT)}…` : text);

/** 對方內容的顯示文字；人員代號換成姓名，清單類欄位改成摘要 */
export const formatTheirs = (
    key: DraftKey,
    value: unknown,
    personName: (id: number) => string,
): string => {
    const blank = '（空白）';
    switch (key) {
        case 'd1Champion':
        case 'd1Leader':
            return typeof value === 'number' ? personName(value) : blank;
        case 'd1Members': {
            const ids = value as number[];
            return ids.length ? ids.map(personName).join('、') : blank;
        }
        case 'd0Criteria': {
            const items = value as string[];
            return items.length ? clip(items.join('、')) : blank;
        }
        case 'd3Containment': {
            const rows = toContainmentPayload(value as CapaDraftState['d3Containment']);
            if (!rows.length) return blank;
            return clip(rows.map(r => `${r.location} 可疑 ${r.suspect_qty ?? '—'}／已檢 ${r.inspected_qty ?? '—'}`
                + `／不良 ${r.ng_qty ?? '—'}${r.disposition ? `（${r.disposition}）` : ''}`).join('；'));
        }
        case 'd4Tool':
            return value === 'fishbone' ? '魚骨圖' : value === '5why' ? '5 Why' : String(value || blank);
        case 'd4FiveWhy': {
            const answers = (value as { answer: string }[]).map(w => w.answer.trim()).filter(Boolean);
            return answers.length ? clip(answers.join(' → ')) : blank;
        }
        case 'd4Fishbone': {
            const causes = Object.values(value as Record<string, string[]>).flat().filter(c => c.trim());
            return causes.length ? clip(causes.join('、')) : blank;
        }
        case 'd7Actions': {
            const checked = (value as { checked?: boolean }[]).filter(a => a.checked).length;
            return checked ? `已勾選 ${checked} 項` : '未勾選';
        }
        default:
            if (typeof value === 'boolean') return value ? '是' : '否';
            return typeof value === 'string' && value.trim() ? clip(value) : blank;
    }
};
