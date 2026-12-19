import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import SimilarCapaPanel from './SimilarCapaPanel';

const state = vi.hoisted(() => ({ data: [] as unknown[], ids: [] as Array<number | null> }));
vi.mock('../../hooks/useCapa', () => ({
    useSimilarCapas: (id: number | null) => {
        state.ids.push(id);
        return { data: state.data };
    },
}));

const item = (overrides: Record<string, unknown>) => ({
    id: 1, no: 'CAPA-001', status: '已結案', created_at: '2026-06-01', close_date: '2026-07-01',
    source_type: 'ncmr', source_no: 'NCMR-001', party: '久鼎', material: '6061-F', spec: '31.9*2.45',
    defect_category: 'E', description: '外徑超差', reasons: ['同廠商／客戶', '同不良類別'],
    root_cause: '模具磨耗', action: '縮短換模週期', follow_up_verdict: null,
    ...overrides,
});

describe('SimilarCapaPanel', () => {
    it('沒有同類問題時不顯示', () => {
        state.data = [];
        render(<SimilarCapaPanel capaId={9} createdAt="2026-12-01T08:00:00" defaultOpen />);
        expect(screen.queryByTestId('similar-capa-panel')).not.toBeInTheDocument();
        expect(state.ids.at(-1)).toBe(9);
    });

    it('列出同類問題的原因、根本原因與對策，並提醒結案後再發生', () => {
        state.data = [
            item({}),
            item({ id: 2, no: 'CAPA-002', status: '進行中', created_at: '2026-12-10', close_date: null,
                root_cause: null, action: null, follow_up_verdict: null }),
        ];
        render(<SimilarCapaPanel capaId={9} createdAt="2026-12-01T08:00:00" defaultOpen />);

        expect(screen.getByText(/曾有 2 件同類問題（其中 1 件結案後又再發生）/)).toBeInTheDocument();
        const [first, second] = screen.getAllByTestId('similar-capa-item');
        expect(first).toHaveTextContent('同廠商／客戶');
        expect(first).toHaveTextContent('根本原因：模具磨耗');
        expect(first).toHaveTextContent('對策：縮短換模週期');
        expect(first).toHaveTextContent('已結案卻再次發生');
        expect(screen.getByRole('link', { name: 'CAPA-001' })).toHaveAttribute('href', '/capa?openId=1');
        expect(second).toHaveTextContent('之後發生');
        expect(second).toHaveTextContent('根本原因：（未填）');
        expect(second).not.toHaveTextContent('已結案卻再次發生');
    });

    it('已結案的 CAPA 預設收合，可展開', () => {
        state.data = [item({ follow_up_verdict: '再發生' })];
        render(<SimilarCapaPanel capaId={9} createdAt="2026-12-01T08:00:00" defaultOpen={false} />);

        const toggle = screen.getByRole('button', { name: '展開' });
        expect(toggle).toHaveAttribute('aria-expanded', 'false');
        fireEvent.click(toggle);
        expect(screen.getByRole('button', { name: '收合' })).toHaveAttribute('aria-expanded', 'true');
        expect(screen.getByText('追蹤：再發生')).toBeInTheDocument();
    });
});
