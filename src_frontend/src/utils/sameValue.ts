const sortObjectKeys = (_key: string, value: unknown) =>
    value !== null && typeof value === 'object' && !Array.isArray(value)
        ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)))
        : value;

/**
 * 比較兩個 JSON 值的內容是否相同；物件鍵的順序不算差異，陣列順序則算。
 * 後端 JSON 回應的物件鍵依字母排序，與畫面編輯時的順序不同，不可直接比對 JSON 字串。
 */
export const sameValue = (a: unknown, b: unknown): boolean =>
    JSON.stringify(a, sortObjectKeys) === JSON.stringify(b, sortObjectKeys);
