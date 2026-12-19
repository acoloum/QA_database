import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import CapaHistoryDialog from './CapaHistoryDialog';

const historyState = vi.hoisted(() => ({
    result: { data: [] as unknown[], isLoading: false, isError: false },
    calls: [] as Array<[number | null, boolean]>,
}));

vi.mock('../../hooks/useCapa', () => ({
    useCapaHistory: (id: number | null, enabled: boolean) => {
        historyState.calls.push([id, enabled]);
        return historyState.result;
    },
}));

const renderDialog = (show = true) =>
    render(<CapaHistoryDialog show={show} capaId={7} capaNo="CAPA-007" onHide={vi.fn()} />);

describe('CapaHistoryDialog', () => {
    beforeEach(() => {
        historyState.calls = [];
        historyState.result = { data: [], isLoading: false, isError: false };
    });

    it('只在開啟時查詢', () => {
        renderDialog(false);
        expect(historyState.calls.at(-1)).toEqual([7, false]);
    });

    it('列出修改欄位的改前改後，空值顯示（空白）', () => {
        historyState.result.data = [
            {
                id: 2, at: '2026-12-19T15:30:00', user: 'admin', action: 'update', action_label: '修改',
                step: 'D4', note: null,
                changes: [{ field: 'D4_root_cause', label: 'D4 根本原因／發生原因', old: '', new: '換刀週期過長' }],
            },
            {
                id: 1, at: '2026-12-18T10:00:00', user: 'qc', action: 'reopen', action_label: '重新開啟',
                step: null, note: '客戶再發', changes: [],
            },
        ];
        renderDialog();

        const entries = screen.getAllByTestId('capa-history-entry');
        expect(entries).toHaveLength(2);
        expect(entries[0]).toHaveTextContent('修改D42026-12-19 15:30admin');
        expect(screen.getByText('D4 根本原因／發生原因')).toBeInTheDocument();
        expect(screen.getByText('（空白）')).toBeInTheDocument();
        expect(screen.getByText('換刀週期過長')).toBeInTheDocument();
        expect(entries[1]).toHaveTextContent('原因：客戶再發');
    });

    it('沒有紀錄時說明上線前的修改未記錄', () => {
        renderDialog();
        expect(screen.getByText(/尚無異動紀錄/)).toBeInTheDocument();
    });
});
