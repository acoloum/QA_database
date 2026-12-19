import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import DeleteCapaDialog from './DeleteCapaDialog';

describe('DeleteCapaDialog', () => {
    it('說明客訴來源會退回待處理', () => {
        render(
            <DeleteCapaDialog show capaNo="CAPA-9" sourceType="complaint" submitting={false}
                onCancel={vi.fn()} onConfirm={vi.fn()} />,
        );

        expect(screen.getByText(/來源客訴會退回「待處理」/)).toBeInTheDocument();
        expect(screen.getByText(/有進行中的橫展任務時無法刪除/)).toBeInTheDocument();
    });
});
