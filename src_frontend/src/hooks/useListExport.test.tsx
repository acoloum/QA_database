import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import toast from 'react-hot-toast';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import api, { ApiError } from '../services/api';
import { downloadResponseBlob } from '../utils/downloadFile';
import { listExportFilename, useListExport } from './useListExport';

vi.mock('../services/api', async () => {
  const { ApiError: RealApiError } = await import('../services/apiError');
  return { default: { get: vi.fn() }, ApiError: RealApiError };
});
vi.mock('../utils/downloadFile', () => ({ downloadResponseBlob: vi.fn() }));
vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
    {children}
  </QueryClientProvider>
);

describe('listExportFilename', () => {
  it('以 <前綴>_<YYYYMMDD>.xlsx 命名並補零', () => {
    expect(listExportFilename('客訴清單', new Date(2026, 0, 5))).toBe('客訴清單_20260105.xlsx');
  });
});

describe('useListExport', () => {
  beforeEach(() => vi.clearAllMocks());

  it('以 blob 下載、去掉空白篩選，並用日期檔名存檔', async () => {
    const blob = new Blob(['xlsx']);
    vi.mocked(api.get).mockResolvedValue({ data: blob });
    const { result } = renderHook(
      () => useListExport<Record<string, unknown>>('/ncmr/export', '不合格品清單'),
      { wrapper },
    );

    await act(async () => {
      await result.current.mutateAsync({ vendor: '甲', status: '', material: undefined, page: undefined });
    });

    expect(api.get).toHaveBeenCalledWith('/ncmr/export', {
      params: { vendor: '甲' },
      responseType: 'blob',
    });
    expect(downloadResponseBlob).toHaveBeenCalledWith(
      blob,
      expect.stringMatching(/^不合格品清單_\d{8}\.xlsx$/),
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    );
    expect(toast.success).toHaveBeenCalledWith('匯出完成');
  });

  it('超過匯出上限時顯示後端訊息', async () => {
    vi.mocked(api.get).mockRejectedValue(new ApiError({
      message: '超過單次匯出上限 10000 筆，請縮小篩選範圍',
      status: 422,
      code: 'EXPORT_TOO_LARGE',
    }));
    const { result } = renderHook(() => useListExport('/capas/export', '矯正措施清單'), { wrapper });

    await act(async () => {
      await result.current.mutateAsync({}).catch(() => undefined);
    });

    expect(downloadResponseBlob).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith('超過單次匯出上限 10000 筆，請縮小篩選範圍');
  });

  it('攔截器已顯示過 toast 的錯誤不重複提示', async () => {
    vi.mocked(api.get).mockRejectedValue(Object.assign(new Error('Network Error'), { _toasted: true }));
    const { result } = renderHook(() => useListExport('/complaints/export', '客訴清單'), { wrapper });

    await act(async () => {
      await result.current.mutateAsync({}).catch(() => undefined);
    });

    expect(toast.error).not.toHaveBeenCalled();
  });
});
