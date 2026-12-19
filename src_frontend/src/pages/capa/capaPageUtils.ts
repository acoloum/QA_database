export const parseCapaOpenId = (searchParams: URLSearchParams) => {
  const raw = searchParams.get('editId') ?? searchParams.get('openId');
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
};

/** 目標結案日即將到期的提醒天數 */
export const DUE_SOON_DAYS = 7;

/**
 * 依距目標結案日天數決定列表提示：逾期（紅）、7 天內到期（黃）；其餘不提示。
 * days 由後端以伺服器日期計算，已結案或未設定時為 null。
 */
export const deadlineBadge = (days: number | null | undefined) => {
  if (days === null || days === undefined) return null;
  if (days < 0) return { label: `逾期 ${-days} 天`, variant: 'danger' as const };
  if (days === 0) return { label: '今天到期', variant: 'warning' as const };
  if (days <= DUE_SOON_DAYS) return { label: `剩 ${days} 天`, variant: 'warning' as const };
  return null;
};
