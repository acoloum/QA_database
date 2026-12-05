import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import NCMRPage from './NCMRPage';

const authMock = vi.fn();
const exportMutate = vi.fn();

vi.mock('../../context/useAuth', () => ({ useAuth: () => authMock() }));
vi.mock('../../hooks/useNCMR', () => ({
  useNCMRList: () => ({ data: { data: [{
    id: 5,
    no: 'NCMR-5',
    date: '2026-08-01',
    source: '巡檢',
    defect_qty: 2,
    result: '待判定',
    status: '待處理',
  }], total: 1 }, isLoading: false }),
  useDeleteNCMR: () => ({ mutateAsync: vi.fn() }),
  useCreateCAPA: () => ({ mutateAsync: vi.fn() }),
  useNCMRDetail: () => ({ data: null }),
}));
vi.mock('../../hooks/useListExport', () => ({
  useListExport: () => ({ mutate: exportMutate, isPending: false }),
}));
vi.mock('../../components/ncmr/NCMRModal', () => ({ default: () => null }));
vi.mock('../../components/ncmr/DispositionModal', () => ({
  default: ({ show }: { show: boolean }) => show ? <h3>唯讀處置明細</h3> : null,
}));
vi.mock('../../components/common/ConfirmActionModal', () => ({ default: () => null }));

describe('NCMRPage 處置明細入口', () => {
  it('只有 ncmr.view 時仍可開啟處置明細', () => {
    authMock.mockReturnValue({
      hasPermission: (permission: string) => permission === 'ncmr.view',
    });
    render(<MemoryRouter><NCMRPage /></MemoryRouter>);

    const result = screen.getByRole('button', { name: '待判定' });
    expect(result).toBeEnabled();
    fireEvent.click(result);
    expect(screen.getByRole('heading', { name: '唯讀處置明細' })).toBeInTheDocument();
  });
});

describe('NCMRPage 匯出 Excel', () => {
  it('依目前篩選條件匯出，不帶分頁參數', () => {
    authMock.mockReturnValue({ hasPermission: () => true });
    render(<MemoryRouter><NCMRPage /></MemoryRouter>);

    // 第一個下拉選單是「來源」
    fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: '巡檢' } });
    fireEvent.click(screen.getByRole('button', { name: /匯出 Excel/ }));

    expect(exportMutate).toHaveBeenCalledTimes(1);
    const filters = exportMutate.mock.calls[0][0];
    expect(filters).toMatchObject({ source: '巡檢' });
    expect(filters.page).toBeUndefined();
    expect(filters.per_page).toBeUndefined();
  });
});
