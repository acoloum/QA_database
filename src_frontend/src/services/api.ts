import axios from 'axios';
import toast from 'react-hot-toast';
import { ApiError } from './apiError';

export { ApiError } from './apiError';

// --- 後端回應 envelope 解包工具 ---

export interface ApiEnvelope<T> {
    data: T;
}

/** 解包後端統一 envelope（{ data: T }），回傳真正的 payload。 */
export const unwrap = <T,>(response: { data: ApiEnvelope<T> }): T => response.data.data;

// 建立 axios 實例
const api = axios.create({
    baseURL: '/api',
});

type StableErrorDetails = Record<string, unknown>;

const isRecord = (value: unknown): value is Record<string, unknown> => (
    typeof value === 'object' && value !== null && !Array.isArray(value)
);

const cloneCompatibleResponse = (
    response: ApiError['response'],
    message: string,
): ApiError['response'] => {
    if (!response || !isRecord(response.data)) return response;
    return {
        ...response,
        data: { ...response.data, error: message },
    };
};

const readStableError = (payload: unknown, status?: number, response?: unknown): ApiError | null => {
    const apiResponse = response as ApiError['response'];
    if (!isRecord(payload)) return null;

    const rawError = payload.error;
    if (typeof rawError === 'string') {
        return new ApiError({ message: rawError, status, response: apiResponse });
    }
    if (payload.success !== false || !isRecord(rawError)) return null;

    if (typeof rawError.message !== 'string' || typeof rawError.code !== 'string') return null;
    const message = rawError.message;
    const code = rawError.code;
    const details = isRecord(rawError.details) ? rawError.details as StableErrorDetails : undefined;
    const detailField = typeof details?.field === 'string' ? details.field : undefined;
    return new ApiError({
        message, status, code, details, field: detailField,
        response: cloneCompatibleResponse(apiResponse, message),
    });
};

/**
 * 下載類請求（responseType: 'blob'）失敗時，錯誤 envelope 也會被包成 Blob；
 * 先還原成 JSON 物件，才能走正式錯誤契約並顯示後端訊息（例如匯出筆數超過上限）。
 */
const readBlobPayload = async (payload: unknown): Promise<unknown> => {
    if (typeof Blob === 'undefined' || !(payload instanceof Blob)) return payload;
    if (!payload.type.includes('json')) return payload;
    try {
        return JSON.parse(await payload.text());
    } catch {
        return payload;
    }
};

// 請求攔截器：自動帶入 Token
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('authToken');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

// 回應攔截器：處理錯誤
api.interceptors.response.use(
    (response) => response,
    async (error) => {
        let { response } = error;
        if (response) {
            const payload = await readBlobPayload(response.data);
            if (payload !== response.data) {
                response = { ...response, data: payload };
            }
        }

        // 1. 只有 401 代表登入失效；403 仍保留 token 供 caller 顯示權限錯誤。
        if (response && response.status === 401) {
            localStorage.removeItem('authToken');
            localStorage.removeItem('username');
            if (window.location.pathname !== '/login') {
                window.location.href = '/login';
                toast.error('登入已過期，請重新登入');
            }
        }

        // 2. 正式 envelope 與 legacy 字串過渡分支
        if (response) {
            const err = readStableError(response.data, response.status, response);
            if (err !== null) {
                // 4xx 驗證錯誤（如「使用者名稱已存在」）→ 不顯示 toast，讓 caller 自行處理
                // 5xx server error → 顯示 toast
                if (response.status >= 500) {
                    toast.error(err.message);
                    err._toasted = true;
                }

                return Promise.reject(err);
            }
        }

        if (response && response.status === 401) {
            return Promise.reject(new ApiError({
                message: '登入已過期，請重新登入',
                status: 401,
                code: 'AUTH_ERROR',
                response,
            }));
        }

        // 3. 處理網路或其他錯誤（沒有 error.data 的情況）
        const genericMsg = error.message || '網路連線異常';
        toast.error(genericMsg);
        const toastedError = error as Error & { _toasted?: boolean };
        toastedError._toasted = true;
        return Promise.reject(toastedError);
    }
);

export default api;
