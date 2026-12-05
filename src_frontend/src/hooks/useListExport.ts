import { useMutation } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import api from '../services/api';
import { apiErrorMessage, apiErrorNeedsToast } from '../services/apiError';
import { compactParams } from '../utils/queryParams';
import { downloadResponseBlob } from '../utils/downloadFile';

const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

/** 下載檔名：<前綴>_<YYYYMMDD>.xlsx，與後端 export_filename 規則一致。 */
export const listExportFilename = (prefix: string, today: Date = new Date()): string => {
    const yyyy = today.getFullYear();
    const mm = String(today.getMonth() + 1).padStart(2, '0');
    const dd = String(today.getDate()).padStart(2, '0');
    return `${prefix}_${yyyy}${mm}${dd}.xlsx`;
};

/**
 * 列表頁「匯出 Excel」：以目前篩選條件（不含分頁）向後端下載整份清單。
 *
 * path 為 api baseURL 之後的路徑（例如 '/ncmr/export'）。超過後端匯出上限時，
 * 後端回 422 EXPORT_TOO_LARGE，這裡直接顯示後端訊息請使用者縮小篩選範圍。
 */
export const useListExport = <P extends object>(path: string, filenamePrefix: string) => useMutation({
    mutationFn: async (filters: P) => {
        const res = await api.get(path, {
            params: compactParams(filters),
            responseType: 'blob',
        });
        downloadResponseBlob(res.data as BlobPart, listExportFilename(filenamePrefix), XLSX_MIME);
    },
    onSuccess: () => {
        toast.success('匯出完成');
    },
    onError: (error: unknown) => {
        if (apiErrorNeedsToast(error)) {
            toast.error(apiErrorMessage(error, '匯出失敗'));
        }
    },
});
