import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import CloseCapaDialog, { type CloseCapaDialogProps } from './CloseCapaDialog';
import { addDays, localToday } from './capaFollowUp';

const renderDialog = (overrides: Partial<CloseCapaDialogProps> = {}) => {
    const props: CloseCapaDialogProps = {
        show: true,
        capaNo: 'CAPA-202612-001',
        leaderName: '王小明',
        sourceType: 'ncmr',
        linkedComplaintCount: 0,
        confirmation: '追蹤期間／批數：5 批\n追蹤結果：全數合格',
        unsavedSteps: [],
        submitting: false,
        onCancel: vi.fn(),
        onConfirm: vi.fn(),
        ...overrides,
    };
    render(<CloseCapaDialog {...props} />);
    return props;
};

describe('CloseCapaDialog', () => {
    it('顯示負責人、效果確認與來源連動，確認後才送出', () => {
        const props = renderDialog();

        expect(screen.getByText('王小明')).toBeInTheDocument();
        expect(screen.getByText(/追蹤結果：全數合格/)).toBeInTheDocument();
        expect(screen.getByText(/來源 NCMR 會改為「矯正完成」/)).toBeInTheDocument();
        expect(screen.queryByTestId('close-unsaved-warning')).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: '確認結案' }));
        expect(props.onConfirm).toHaveBeenCalledWith(addDays(localToday(), 90));
    });

    it('效果追蹤日預設 90 天後，可清空表示不追蹤', () => {
        const props = renderDialog();
        const input = screen.getByLabelText('效果追蹤日（選填）');
        expect(input).toHaveValue(addDays(localToday(), 90));

        fireEvent.change(input, { target: { value: '' } });
        fireEvent.click(screen.getByRole('button', { name: '確認結案' }));
        expect(props.onConfirm).toHaveBeenCalledWith(null);
    });

    it('效果追蹤日不可早於明天', () => {
        renderDialog();
        fireEvent.change(screen.getByLabelText('效果追蹤日（選填）'), { target: { value: localToday() } });

        expect(screen.getByText('效果追蹤日須晚於今天')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: '確認結案' })).toBeDisabled();
    });

    it('有未儲存步驟時紅字提醒，按鈕改為「仍要結案」', () => {
        renderDialog({ unsavedSteps: ['D2 問題描述', '基本資訊'] });

        expect(screen.getByTestId('close-unsaved-warning')).toHaveTextContent('D2 問題描述、基本資訊');
        expect(screen.getByRole('button', { name: '仍要結案' })).toBeEnabled();
    });

    it('客訴來源顯示共用客訴張數；送出中停用按鈕', () => {
        renderDialog({ sourceType: 'complaint', linkedComplaintCount: 3, submitting: true, leaderName: null });

        expect(screen.getByText(/共 3 張/)).toBeInTheDocument();
        expect(screen.getByText('（未指定）')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /結案中/ })).toBeDisabled();
        expect(screen.getByRole('button', { name: '取消' })).toBeDisabled();
    });
});
