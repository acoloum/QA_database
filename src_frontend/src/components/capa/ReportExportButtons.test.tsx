import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import ReportExportButtons from './ReportExportButtons';

const mocks = vi.hoisted(() => ({
    download: vi.fn(),
    toastError: vi.fn(),
}));

vi.mock('../../hooks/useCapa', () => ({ download8DReport: mocks.download }));
vi.mock('react-hot-toast', () => ({ default: { error: mocks.toastError } }));

describe('ReportExportButtons', () => {
    beforeEach(() => {
        mocks.download.mockReset();
        mocks.toastError.mockReset();
    });

    it('下載中兩顆按鈕都停用並顯示匯出中，完成後恢復', async () => {
        let finish: () => void = () => undefined;
        mocks.download.mockReturnValue(new Promise<void>(resolve => { finish = resolve; }));
        render(<ReportExportButtons capaId={5} capaNo="CAPA-005" />);

        fireEvent.click(screen.getByRole('button', { name: '匯出 PDF' }));

        expect(mocks.download).toHaveBeenCalledWith(5, 'pdf', 'CAPA-005');
        expect(screen.getByRole('button', { name: /PDF 匯出中/ })).toBeDisabled();
        expect(screen.getByRole('button', { name: '匯出 Excel' })).toBeDisabled();

        fireEvent.click(screen.getByRole('button', { name: '匯出 Excel' }));
        expect(mocks.download).toHaveBeenCalledTimes(1);

        await act(async () => { finish(); });
        expect(screen.getByRole('button', { name: '匯出 PDF' })).toBeEnabled();
        expect(screen.getByRole('button', { name: '匯出 Excel' })).toBeEnabled();
    });

    it('下載失敗時提示並恢復按鈕', async () => {
        mocks.download.mockRejectedValue(new Error('boom'));
        render(<ReportExportButtons capaId={5} />);

        await act(async () => {
            fireEvent.click(screen.getByRole('button', { name: '匯出 Excel' }));
        });

        expect(mocks.toastError).toHaveBeenCalledWith('Excel 匯出失敗');
        expect(screen.getByRole('button', { name: '匯出 Excel' })).toBeEnabled();
    });
});
