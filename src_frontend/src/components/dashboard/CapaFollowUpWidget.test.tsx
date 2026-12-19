import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import CapaFollowUpWidget from './CapaFollowUpWidget';

const state = vi.hoisted(() => ({ data: [] as unknown[] }));
vi.mock('../../hooks/useCapa', () => ({
    useCapaFollowUpsDue: () => ({ data: state.data, isLoading: false }),
}));

const Where = () => <div data-testid="where">{useLocation().pathname + useLocation().search}</div>;

const renderWidget = () => render(
    <MemoryRouter initialEntries={['/']}>
        <Routes>
            <Route path="/" element={<CapaFollowUpWidget />} />
            <Route path="/capa" element={<Where />} />
        </Routes>
    </MemoryRouter>,
);

describe('CapaFollowUpWidget', () => {
    it('沒有待追蹤時顯示完成訊息', () => {
        state.data = [];
        renderWidget();
        expect(screen.getByText('7 天內沒有需要追蹤的 CAPA')).toBeInTheDocument();
    });

    it('列出待追蹤並可點擊開啟 CAPA', () => {
        state.data = [
            { id: 5, no: 'CAPA-005', owner: '王小明', follow_up_due: '2026-12-15', days_to_follow_up: -4 },
            { id: 6, no: 'CAPA-006', owner: '', follow_up_due: '2026-12-22', days_to_follow_up: 3 },
        ];
        renderWidget();

        expect(screen.getByText('2 筆')).toBeInTheDocument();
        expect(screen.getByText('追蹤逾期 4 天')).toBeInTheDocument();
        expect(screen.getByText('3 天後追蹤')).toBeInTheDocument();
        fireEvent.click(screen.getByText('CAPA-006'));
        expect(screen.getByTestId('where')).toHaveTextContent('/capa?openId=6');
    });
});
