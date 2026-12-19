import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import ReopenCapaDialog, { REOPEN_REASON_MAX } from './ReopenCapaDialog';

const renderDialog = (onConfirm = vi.fn()) => {
    render(
        <ReopenCapaDialog show capaNo="CAPA-001" submitting={false} onCancel={vi.fn()} onConfirm={onConfirm} />,
    );
    return onConfirm;
};

describe('ReopenCapaDialog', () => {
    it('requires a reason before confirming', () => {
        renderDialog();

        expect(screen.getByRole('button', { name: '確認重新開啟' })).toBeDisabled();
        fireEvent.change(screen.getByLabelText(/重新開啟原因/), { target: { value: '   ' } });
        expect(screen.getByRole('button', { name: '確認重新開啟' })).toBeDisabled();
    });

    it('sends the trimmed reason', () => {
        const onConfirm = renderDialog();

        fireEvent.change(screen.getByLabelText(/重新開啟原因/), { target: { value: '  客戶再發  ' } });
        fireEvent.click(screen.getByRole('button', { name: '確認重新開啟' }));

        expect(onConfirm).toHaveBeenCalledWith('客戶再發');
    });

    it('blocks reasons over the limit', () => {
        renderDialog();

        fireEvent.change(screen.getByLabelText(/重新開啟原因/), {
            target: { value: 'x'.repeat(REOPEN_REASON_MAX + 1) },
        });

        expect(screen.getByRole('button', { name: '確認重新開啟' })).toBeDisabled();
        expect(screen.getByText(`原因不可超過 ${REOPEN_REASON_MAX} 字`)).toBeInTheDocument();
    });
});
