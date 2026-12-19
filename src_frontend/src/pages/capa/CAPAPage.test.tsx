import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import CAPAPage from './CAPAPage';

const listState = vi.hoisted(() => ({ items: [] as Array<Record<string, unknown>> }));

vi.mock('../../hooks/useCapa', () => ({
  CAPA_SEVERITY_VARIANT: {},
  CAPA_STATUS_VARIANT: {},
  useCapaList: () => ({ data: { data: listState.items, total: listState.items.length }, isLoading: false }),
  useDeleteCapa: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

vi.mock('../../context/useAuth', () => ({
  useAuth: () => ({ hasPermission: () => true }),
}));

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
          <Route path="/capa" element={<CAPAPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('CAPAPage', () => {
  it('opens CAPA modal from editId query param and clears the URL', async () => {
    renderPage('/capa?editId=42');

    expect(screen.getByTestId('capa-modal')).toHaveTextContent('CAPA 42');
    await waitFor(() => expect(window.location.search).toBe(''));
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
});
