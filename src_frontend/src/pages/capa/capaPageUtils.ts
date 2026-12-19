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

/** 列表篩選條件（存在網址上，換頁回來或分享連結都會保留） */
export interface CapaFilters {
  sourceType: string;
  status: string;
  dateFrom: string;
  dateTo: string;
  keyword: string;
  rigor: string;
  severity: string;
  /** '' 全部、'me' 我負責的、其餘為品管人員代號 */
  leader: string;
  overdue: boolean;
  page: number;
}

/** 篩選欄位 ↔ 網址參數名稱 */
const FILTER_PARAM: Record<Exclude<keyof CapaFilters, 'overdue' | 'page'>, string> = {
  sourceType: 'source_type',
  status: 'status',
  dateFrom: 'date_from',
  dateTo: 'date_to',
  keyword: 'q',
  rigor: 'rigor',
  severity: 'severity',
  leader: 'leader',
};

/** 會被清掉的一次性參數（開啟指定 CAPA 用） */
export const OPEN_PARAMS = ['editId', 'openId'] as const;

export const readCapaFilters = (searchParams: URLSearchParams): CapaFilters => {
  const text = (key: string) => searchParams.get(key) ?? '';
  const page = Number(searchParams.get('page'));
  return {
    sourceType: text(FILTER_PARAM.sourceType),
    status: text(FILTER_PARAM.status),
    dateFrom: text(FILTER_PARAM.dateFrom),
    dateTo: text(FILTER_PARAM.dateTo),
    keyword: text(FILTER_PARAM.keyword),
    rigor: text(FILTER_PARAM.rigor),
    severity: text(FILTER_PARAM.severity),
    leader: text(FILTER_PARAM.leader),
    overdue: searchParams.get('overdue') === '1',
    page: Number.isInteger(page) && page > 1 ? page : 1,
  };
};

/**
 * 套用篩選變更後的網址參數：空值不寫入；改了任何篩選條件就回到第 1 頁。
 * 不認得的參數（例如開啟 CAPA 用的 openId）原樣保留，交給呼叫端處理。
 */
export const applyCapaFilters = (
  searchParams: URLSearchParams,
  patch: Partial<CapaFilters>,
): URLSearchParams => {
  const next = new URLSearchParams(searchParams);
  const filterChanged = Object.keys(patch).some(k => k !== 'page');
  for (const [key, param] of Object.entries(FILTER_PARAM) as [keyof typeof FILTER_PARAM, string][]) {
    if (!(key in patch)) continue;
    const value = (patch[key] ?? '').trim();
    if (value) next.set(param, key === 'keyword' ? patch[key]! : value);
    else next.delete(param);
  }
  if ('overdue' in patch) {
    if (patch.overdue) next.set('overdue', '1');
    else next.delete('overdue');
  }
  const page = filterChanged ? 1 : patch.page;
  if (page !== undefined) {
    if (page > 1) next.set('page', String(page));
    else next.delete('page');
  }
  return next;
};

/** 清除全部篩選條件，只保留不認得的參數 */
export const clearCapaFilters = (searchParams: URLSearchParams): URLSearchParams => {
  const next = new URLSearchParams(searchParams);
  [...Object.values(FILTER_PARAM), 'overdue', 'page'].forEach(p => next.delete(p));
  return next;
};
