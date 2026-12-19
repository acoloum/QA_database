import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import CapaConflictAlert from './CapaConflictAlert';

const conflict = {
    editor: '編輯者乙',
    at: '12/20 14:32',
    fields: [{ key: 'd2What' as const, label: 'What（是什麼）', theirs: '內徑超差 0.05' }],
};

const renderAlert = (props: Partial<Parameters<typeof CapaConflictAlert>[0]> = {}) => {
    const handlers = { onApplyTheirs: vi.fn(), onShowHistory: vi.fn(), onDismiss: vi.fn() };
    render(<CapaConflictAlert conflict={conflict} personName={String} readonly={false} {...handlers} {...props} />);
    return handlers;
};

describe('CapaConflictAlert', () => {
    it('列出兩人都改過的欄位與對方的內容，可改用對方的內容', () => {
        const { onApplyTheirs, onShowHistory } = renderAlert();

        expect(screen.getByText(/編輯者乙（12\/20 14:32） 也修改了這個分頁/)).toBeInTheDocument();
        expect(screen.getByText('內徑超差 0.05')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: '改用編輯者乙的內容' }));
        expect(onApplyTheirs).toHaveBeenCalledWith('d2What');
        fireEvent.click(screen.getByRole('button', { name: /查看異動紀錄/ }));
        expect(onShowHistory).toHaveBeenCalled();
    });

    it('沒有撞到的欄位時說明對方沒有動到你改的欄位', () => {
        renderAlert({ conflict: { ...conflict, fields: [] } });

        expect(screen.getByText('你改的欄位編輯者乙沒有動到。')).toBeInTheDocument();
    });

    it('唯讀時不顯示改用按鈕', () => {
        renderAlert({ readonly: true });

        expect(screen.queryByRole('button', { name: /改用/ })).not.toBeInTheDocument();
    });
});
