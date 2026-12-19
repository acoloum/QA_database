// 結案後效果追蹤（與後端 capa_service 的 FOLLOW_UP_* 常數一致）
export const FOLLOW_UP_DEFAULT_DAYS = 90;
export const FOLLOW_UP_REMIND_DAYS = 7;
export const FOLLOW_UP_MAX_DAYS = 730;
export const FOLLOW_UP_RESULT_MAX = 1000;
export const FOLLOW_UP_VERDICTS = ['有效', '再發生'] as const;
export type FollowUpVerdict = typeof FOLLOW_UP_VERDICTS[number];

/** 本地今天（YYYY-MM-DD） */
export const localToday = (now: Date = new Date()) => {
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

/** YYYY-MM-DD 加減天數，以 UTC 計算避免時區差一天；格式不符回傳空字串 */
export const addDays = (iso: string, days: number) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
    if (!match) return '';
    const [, y, m, d] = match.map(Number);
    return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
};

/** 效果追蹤日檢查：空值表示不追蹤；須晚於今天且在兩年內。回傳錯誤訊息或 null */
export const followUpDueError = (due: string, today: string) => {
    if (!due) return null;
    if (due <= today) return '效果追蹤日須晚於今天';
    if (due > addDays(today, FOLLOW_UP_MAX_DAYS)) return '效果追蹤日不可超過結案後兩年';
    return null;
};

/**
 * 距效果追蹤日天數的提示（後端以伺服器日期計算，已登錄或未設定為 null）：
 * 逾期紅、今天或 7 天內黃，更晚則以灰色顯示剩餘天數。
 */
export const followUpBadge = (days: number | null | undefined) => {
    if (days === null || days === undefined) return null;
    if (days < 0) return { label: `追蹤逾期 ${-days} 天`, variant: 'danger' as const };
    if (days === 0) return { label: '今天追蹤', variant: 'warning' as const };
    if (days <= FOLLOW_UP_REMIND_DAYS) return { label: `${days} 天後追蹤`, variant: 'warning' as const };
    return { label: `${days} 天後追蹤`, variant: 'secondary' as const };
};

export const VERDICT_VARIANT: Record<string, string> = { 有效: 'success', 再發生: 'danger' };
