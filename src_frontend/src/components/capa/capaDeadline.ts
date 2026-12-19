// 目標結案日：開立時依嚴重度自動帶入，天數自開立日起算（與後端 SEVERITY_TARGET_DAYS 一致）
export const SEVERITY_TARGET_DAYS: Record<string, number> = {
    Critical: 14,
    Major: 30,
    Minor: 45,
};

export const TARGET_DEADLINE_HINT =
    '依嚴重度自動帶入：Critical 14 天、Major 30 天、Minor 45 天（自開立日起算），可手動修改';

/**
 * 依開立日（YYYY-MM-DD 開頭的字串）與嚴重度推算目標結案日，回傳 YYYY-MM-DD；
 * 嚴重度未知或日期格式不符時回傳空字串。以 UTC 計算日期，避免時區造成差一天。
 */
export const targetDeadline = (openedDate: string | null | undefined, severity: string): string => {
    const days = SEVERITY_TARGET_DAYS[severity];
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(openedDate ?? '');
    if (!days || !match) return '';
    const [, y, m, d] = match.map(Number);
    return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
};
