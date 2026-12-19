import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import api from '../services/api';
import toast from 'react-hot-toast';
import { downloadResponseBlob } from '../utils/downloadFile';
import { ApiError } from '../services/apiError';
import type { CAPADetail, CAPAHistoryEntry, CAPAListItem, CAPASimilarItem, PaginatedResponse } from '../types';
import { capaKeys, complaintKeys, ncmrKeys } from './queryKeys';

export interface CapaListParams {
    source_type?: string;
    status?: string;
    date_from?: string;
    date_to?: string;
    /** 關鍵字：8D單號、負責人、來源單號、廠商／客戶、不良描述 */
    q?: string;
    rigor?: string;
    severity?: string;
    /** '1'：只看進行中且已過目標結案日 */
    overdue?: '1';
    /** 負責人（品管人員代號） */
    leader_id?: number;
    page?: number;
    per_page?: number;
}

// ── CAPA 列表 ─────────────────────────────────────────────────
export const useCapaList = (params: CapaListParams = {}) => {
    return useQuery({
        queryKey: capaKeys.list(params),
        queryFn: async () => {
            const res = await api.get<PaginatedResponse<CAPAListItem>>('/capas', { params });
            return res.data;
        },
        // 列表短期內不重抓，避免切頁/聚焦視窗時重複請求
        staleTime: 60 * 1000,
    });
};

// ── CAPA 明細 ─────────────────────────────────────────────────
export const useCapaDetail = (id: number | null) => {
    return useQuery({
        queryKey: capaKeys.detail(id),
        queryFn: async () => {
            const res = await api.get<CAPADetail>(`/capas/${id}`);
            return res.data;
        },
        enabled: !!id,
        staleTime: 60 * 1000,
    });
};

// ── 異動歷程 ─────────────────────────────────────────────────
export const useCapaHistory = (id: number | null, enabled: boolean) => {
    return useQuery({
        queryKey: capaKeys.history(id),
        queryFn: async () => {
            const res = await api.get<CAPAHistoryEntry[]>(`/capas/${id}/history`);
            return res.data;
        },
        enabled: enabled && !!id,
    });
};

// ── 同類問題 ─────────────────────────────────────────────────
export const useSimilarCapas = (id: number | null) => {
    return useQuery({
        queryKey: capaKeys.similar(id),
        queryFn: async () => {
            const res = await api.get<CAPASimilarItem[]>(`/capas/${id}/similar`);
            return res.data;
        },
        enabled: !!id,
        staleTime: 5 * 60 * 1000,
    });
};

// ── 逾期 CAPA（Dashboard）────────────────────────────────────
export const useOverdueCapas = () => {
    return useQuery({
        queryKey: capaKeys.overdue,
        queryFn: async () => {
            const res = await api.get<CAPAListItem[]>('/capas/overdue');
            return res.data;
        },
        refetchInterval: 5 * 60 * 1000,
    });
};

// ── 待效果追蹤 CAPA（Dashboard）──────────────────────────────
export const useCapaFollowUpsDue = () => {
    return useQuery({
        queryKey: capaKeys.followUpsDue,
        queryFn: async () => {
            const res = await api.get<CAPAListItem[]>('/capas/follow-ups-due');
            return res.data;
        },
        refetchInterval: 5 * 60 * 1000,
    });
};

// ── 登錄效果追蹤 ─────────────────────────────────────────────
export const useRecordCapaFollowUp = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, verdict, result }: { id: number; verdict: string; result: string }) => {
            const res = await api.post<CAPADetail>(`/capas/${id}/follow-up`, { verdict, result });
            return res.data;
        },
        onSuccess: (_data, vars) => {
            toast.success('已登錄效果追蹤');
            qc.invalidateQueries({ queryKey: capaKeys.detail(vars.id) });
            qc.invalidateQueries({ queryKey: capaKeys.root });
            qc.invalidateQueries({ queryKey: capaKeys.followUpsDue });
        },
        onError: (err: Error) => {
            toast.error(`登錄失敗：${err.message}`);
        },
    });
};

// ── 步驟更新 ─────────────────────────────────────────────────
export const useUpdateCapaStep = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, data }: { id: number; data: Record<string, unknown> }) => {
            const res = await api.patch<CAPADetail>(`/capas/${id}/step`, data);
            return res.data;
        },
        onSuccess: (data, vars) => {
            toast.success('儲存成功');
            // 先用回傳的明細更新快取：各分頁的內容指紋立即換新，接著再存別的分頁不會被自己擋下
            qc.setQueryData(capaKeys.detail(vars.id), data);
            qc.invalidateQueries({ queryKey: capaKeys.detail(vars.id) });
            qc.invalidateQueries({ queryKey: capaKeys.root });
            // D6 驗證通過 / D7 任務變動會影響 D8 結案條件，須一併重新查詢
            qc.invalidateQueries({ queryKey: capaKeys.closeGate(vars.id) });
            qc.invalidateQueries({ queryKey: capaKeys.d6Gate(vars.id) });
        },
        onError: (err: Error, vars) => {
            if (err instanceof ApiError && err.code === 'CONFLICT') {
                // 分頁已被他人修改：重新載入最新內容（未儲存的修改由草稿保留），訊息多停留一會
                toast.error(err.message, { duration: 8000 });
                qc.invalidateQueries({ queryKey: capaKeys.detail(vars.id) });
                return;
            }
            toast.error(`儲存失敗：${err.message}`);
        },
    });
};

// ── D6 Gate 查詢 ─────────────────────────────────────────────
export const useD6Gate = (capaId: number | null) => {
    return useQuery({
        queryKey: capaKeys.d6Gate(capaId),
        queryFn: async () => {
            const res = await api.get<{ d6_passed: boolean }>(`/capas/${capaId}/d6-gate`);
            return res.data;
        },
        enabled: !!capaId,
    });
};

// ── 結案 Gate 查詢 ─────────────────────────────────────────────
export const useCapaCloseGate = (capaId: number | null) => {
    return useQuery({
        queryKey: capaKeys.closeGate(capaId),
        queryFn: async () => {
            const res = await api.get<{
                can_close: boolean;
                d6_passed: boolean;
                blocking_tasks: unknown[];
                missing_steps: string[];
            }>(`/capas/${capaId}/close-gate`);
            return res.data;
        },
        enabled: !!capaId,
    });
};

// ── D8 結案 ───────────────────────────────────────────────────
export interface CloseCapaInput {
    id: number;
    D8_confirmation: string;
    /** 結案後效果追蹤日（YYYY-MM-DD）；null 表示不追蹤 */
    follow_up_due: string | null;
}

export const useCloseCapa = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, D8_confirmation, follow_up_due }: CloseCapaInput) => {
            const res = await api.post<CAPADetail>(`/capas/${id}/close`, { D8_confirmation, follow_up_due });
            return res.data;
        },
        onSuccess: (_data, vars) => {
            toast.success('CAPA 已結案');
            qc.invalidateQueries({ queryKey: capaKeys.detail(vars.id) });
            qc.invalidateQueries({ queryKey: capaKeys.root });
            qc.invalidateQueries({ queryKey: capaKeys.overdue });
            qc.invalidateQueries({ queryKey: capaKeys.followUpsDue });
        },
        onError: (err: Error) => {
            toast.error(`結案失敗：${err.message}`);
        },
    });
};

// ── 重新開啟（已結案 → 進行中）────────────────────────────────
export const useReopenCapa = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
            const res = await api.post<CAPADetail>(`/capas/${id}/reopen`, { reason });
            return res.data;
        },
        onSuccess: (_data, vars) => {
            toast.success('CAPA 已重新開啟');
            qc.invalidateQueries({ queryKey: capaKeys.detail(vars.id) });
            qc.invalidateQueries({ queryKey: capaKeys.root });
            qc.invalidateQueries({ queryKey: capaKeys.overdue });
            qc.invalidateQueries({ queryKey: capaKeys.followUpsDue });
            // 來源 NCMR／客訴的狀態會一起退回
            qc.invalidateQueries({ queryKey: ncmrKeys.root });
            qc.invalidateQueries({ queryKey: ncmrKeys.detailRoot });
            qc.invalidateQueries({ queryKey: complaintKeys.root });
            qc.invalidateQueries({ queryKey: complaintKeys.detailRoot });
        },
        onError: (err: Error) => {
            toast.error(`重新開啟失敗：${err.message}`);
        },
    });
};

// ── 刪除 CAPA（原因必填，寫入稽核）────────────────────────────
export const useDeleteCapa = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, reason }: { id: number; reason: string }) => {
            await api.delete(`/capas/${id}`, { data: { reason } });
        },
        onSuccess: () => {
            toast.success('CAPA 已刪除');
            qc.invalidateQueries({ queryKey: capaKeys.root });
            qc.invalidateQueries({ queryKey: capaKeys.overdue });
            // 來源 NCMR／客訴會退回「待處理」
            qc.invalidateQueries({ queryKey: ncmrKeys.root });
            qc.invalidateQueries({ queryKey: ncmrKeys.detailRoot });
            qc.invalidateQueries({ queryKey: complaintKeys.root });
            qc.invalidateQueries({ queryKey: complaintKeys.detailRoot });
        },
        onError: (err: Error) => {
            toast.error(`刪除失敗：${err.message}`);
        },
    });
};

// ── 從 NCMR 開立 CAPA ─────────────────────────────────────────
export const useOpenCapaFromNcmr = () => {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: async ({
            ncmrId,
            severity = 'Major',
        }: {
            ncmrId: number;
            severity?: string;
        }) => {
            const res = await api.post(`/ncmr/${ncmrId}/open-capa`, { severity });
            return res.data;
        },
        onSuccess: () => {
            toast.success('CAPA 已開立');
            qc.invalidateQueries({ queryKey: capaKeys.root });
            qc.invalidateQueries({ queryKey: ncmrKeys.root });
        },
        onError: (err: Error) => {
            toast.error(`開立失敗：${err.message}`);
        },
    });
};

// ── 常數 ─────────────────────────────────────────────────────
export const CAPA_SEVERITY_VARIANT: Record<string, string> = {
    Critical: 'danger',
    Major:    'warning',
    Minor:    'info',
};

export const CAPA_STATUS_VARIANT: Record<string, string> = {
    '進行中': 'primary',
    '已結案': 'success',
};

export const RIGOR_STEPS: Record<string, number[]> = {
    '完整8D': [0, 1, 2, 3, 4, 5, 6, 7, 8],
    '簡化5D':  [2, 3, 4, 5, 6, 8],   // 需與後端 capa_service.RIGOR_STEPS 一致
};

export const D_STEP_LABELS: Record<number, string> = {
    0: 'D0 緊急應對',
    1: 'D1 成立團隊',
    2: 'D2 問題描述',
    3: 'D3 暫時對策',
    4: 'D4 根本原因',
    5: 'D5 永久對策',
    6: 'D6 實施驗證',
    7: 'D7 橫向展開',
    8: 'D8 結案確認',
};

// ── 8D 報表下載 ────────────────────────────────────────────────
/** 下載檔名用單號（與後端一致），沒有單號才退回內部編號；移除 Windows 檔名不允許的字元 */
export const reportFileName = (capaId: number, capaNo: string | null | undefined, ext: string) =>
    `8D_${(capaNo || String(capaId)).replace(/[\\/:*?"<>|]/g, '_')}.${ext}`;

export const download8DReport = async (
    capaId: number, format: 'pdf' | 'excel', capaNo?: string | null,
) => {
    const ext  = format === 'pdf' ? 'pdf' : 'xlsx';
    const mime = format === 'pdf'
        ? 'application/pdf'
        : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

    const res = await api.get(`/capas/${capaId}/report/${format}`, {
        responseType: 'blob',
    });

    downloadResponseBlob(res.data as BlobPart, reportFileName(capaId, capaNo, ext), mime);
};
