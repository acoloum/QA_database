import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import CAPAPage from './CAPAPage';

const listState = vi.hoisted(() => ({
  items: [] as Array<Record<string, unknown>>,
  lastParams: {} as Record<string, unknown>,
}));

vi.mock('../../hooks/useCapa', () => ({
  CAPA_SEVERITY_VARIANT: {},
  CAPA_STATUS_VARIANT: {},
  useCapaList: (params: Record<string, unknown>) => {
    listState.lastParams = params;
    return { data: { data: listState.items, total: listState.items.length }, isLoading: false };
  },
  useDeleteCapa: () => ({ mutate: deleteState.mutate, isPending: false }),
}));

const deleteState = vi.hoisted(() => ({ mutate: vi.fn() }));

const authState = vi.hoisted(() => ({ inspectorId: null as number | null }));
vi.mock('../../context/useAuth', () => ({
  useAuth: () => ({ hasPermission: () => true, user: { inspector_id: authState.inspectorId } }),
}));

vi.mock('../../hooks/useInspectors', () => ({
  useInspectors: () => ({ data: [{ id: 3, name: '王小明' }, { id: 7, name: '陳大華' }] }),
}));

/** 顯示目前網址參數，用來確認篩選條件寫回網址 */
const LocationProbe = () => <div data-testid="location">{decodeURIComponent(useLocation().search)}</div>;

const listItem = (id: number, status: string) => ({
  id, no: `CAPA-${id}`, source_type: 'ncmr', source_id: id, rigor: '簡化5D', status,
  severity: 'Minor', owner: '負責人', create_date: null, deadline: null,
  progress_percent: 50, vendor: '廠商', ncmr_description: '不良',
});

vi.mock('../../components/capa/CAPAModal', () => ({
  default: ({ show, capaId }: { show: boolean; capaId: number | null }) =>
    show ? <div data-testid="capa-modal">CAPA {capaId}</div> : null,
}));

const renderPage = (initialEntry: string) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/capa" element={<><CAPAPage /><LocationProbe /></>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('CAPAPage', () => {
  it('opens CAPA modal from editId query param and clears the URL', async () => {
    renderPage('/capa?editId=42');

    expect(screen.getByTestId('capa-modal')).toHaveTextContent('CAPA 42');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^$/));
  });

  it('開啟 CAPA 的參數清掉後，篩選條件仍保留在網址上', async () => {
    renderPage('/capa?openId=5&status=進行中');

    expect(screen.getByTestId('capa-modal')).toHaveTextContent('CAPA 5');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('?status=進行中'));
    expect(listState.lastParams.status).toBe('進行中');
  });

  it('從網址還原篩選條件與頁碼，「我負責的」換成帳號對應的品管人員', () => {
    authState.inspectorId = 7;
    renderPage('/capa?status=進行中&leader=me&overdue=1&page=3');

    expect(listState.lastParams).toMatchObject({ status: '進行中', leader_id: 7, overdue: '1', page: 3 });
    expect(screen.getByLabelText('負責人')).toHaveValue('me');
    expect(screen.getByLabelText('只看逾期')).toBeChecked();
    authState.inspectorId = null;
  });

  it('帳號沒有對應品管人員時不顯示「我負責的」，網址上的 me 也不套用', () => {
    renderPage('/capa?leader=me');

    expect(screen.queryByRole('option', { name: '我負責的' })).not.toBeInTheDocument();
    expect(screen.getByLabelText('負責人')).toHaveValue('');
    expect(listState.lastParams.leader_id).toBeUndefined();
  });

  it('改篩選條件寫回網址並回到第 1 頁，清除篩選全部拿掉', async () => {
    renderPage('/capa?page=4&severity=Minor');

    fireEvent.change(screen.getByLabelText('負責人'), { target: { value: '3' } });
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('?severity=Minor&leader=3'));
    expect(listState.lastParams).toMatchObject({ leader_id: 3, severity: 'Minor', page: 1 });

    fireEvent.click(screen.getByRole('button', { name: '清除篩選' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^$/));
  });

  it('does not open modal for invalid query params', () => {
    renderPage('/capa?editId=abc');

    expect(screen.queryByTestId('capa-modal')).not.toBeInTheDocument();
  });

  it('disables delete for closed CAPA and explains why', () => {
    listState.items = [listItem(1, '進行中'), listItem(2, '已結案')];
    renderPage('/capa');

    const [openDelete, closedDelete] = screen.getAllByRole('button', { name: '刪除' });
    expect(openDelete).toBeEnabled();
    expect(closedDelete).toBeDisabled();
    expect(closedDelete.parentElement).toHaveAttribute('title', expect.stringContaining('重新開啟'));
    listState.items = [];
  });

  it('刪除須填原因，送出單號與原因', () => {
    listState.items = [listItem(5, '進行中')];
    renderPage('/capa');

    fireEvent.click(screen.getByRole('button', { name: '刪除' }));
    expect(screen.getByText('刪除 CAPA CAPA-5')).toBeInTheDocument();
    expect(screen.getByText(/來源 NCMR 會退回「待處理」/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '確認刪除' })).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/刪除原因/), { target: { value: ' 重複開立 ' } });
    fireEvent.click(screen.getByRole('button', { name: '確認刪除' }));

    expect(deleteState.mutate).toHaveBeenCalledWith({ id: 5, reason: '重複開立' }, expect.anything());
    listState.items = [];
  });

  it('關鍵字防抖後送出，篩選條件帶進查詢參數', async () => {
    renderPage('/capa');

    fireEvent.change(screen.getByLabelText('關鍵字'), { target: { value: '  大成  ' } });
    fireEvent.change(screen.getByLabelText('嚴重度'), { target: { value: 'Major' } });
    fireEvent.click(screen.getByLabelText('只看逾期'));

    await waitFor(() => expect(listState.lastParams.q).toBe('大成'));
    expect(listState.lastParams).toMatchObject({ severity: 'Major', overdue: '1', page: 1 });

    fireEvent.click(screen.getByRole('button', { name: '清除篩選' }));
    await waitFor(() => expect(listState.lastParams.q).toBeUndefined());
    expect(listState.lastParams.severity).toBeUndefined();
    expect(listState.lastParams.overdue).toBeUndefined();
  });

  it('目標結案日逾期標紅並顯示天數，即將到期標黃', () => {
    listState.items = [
      { ...listItem(1, '進行中'), deadline: '2026-12-01', days_to_deadline: -5 },
      { ...listItem(2, '進行中'), deadline: '2026-12-25', days_to_deadline: 3 },
      { ...listItem(3, '已結案'), deadline: '2026-11-01', days_to_deadline: null },
    ];
    renderPage('/capa');

    expect(screen.getByText('逾期 5 天')).toBeInTheDocument();
    expect(screen.getByText('2026-12-01')).toHaveClass('text-danger');
    expect(screen.getByText('剩 3 天')).toBeInTheDocument();
    expect(screen.getByText('2026-11-01')).not.toHaveClass('text-danger');
    listState.items = [];
  });

  it('已結案列顯示效果追蹤提示與判定', () => {
    listState.items = [
      { ...listItem(1, '已結案'), follow_up_due: '2026-12-10', days_to_follow_up: -2 },
      { ...listItem(2, '已結案'), follow_up_due: '2027-03-01', days_to_follow_up: 70 },
      { ...listItem(3, '已結案'), follow_up_due: '2026-12-01', follow_up_verdict: '再發生' },
    ];
    renderPage('/capa');

    expect(screen.getByText('追蹤逾期 2 天')).toHaveAttribute('title', '效果追蹤日：2026-12-10');
    expect(screen.getByText('70 天後追蹤')).toBeInTheDocument();
    expect(screen.getByText('追蹤：再發生')).toBeInTheDocument();
    listState.items = [];
  });
});
