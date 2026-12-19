import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import CapaFollowUpPanel from './CapaFollowUpPanel';
import { addDays, localToday } from './capaFollowUp';

const auth = vi.hoisted(() => ({ canClose: true }));
vi.mock('../../context/useAuth', () => ({
    useAuth: () => ({ hasPermission: (p: string) => p !== 'capa.close' || auth.canClose }),
}));

const pending = { due: addDays(localToday(), 3), verdict: null, result: null, done_date: null, by: null };

describe('CapaFollowUpPanel', () => {
    beforeEach(() => { auth.canClose = true; });

    it('未設定追蹤日時只顯示說明', () => {
        render(<CapaFollowUpPanel followUp={{ ...pending, due: null }} submitting={false}
            onSubmit={vi.fn()} onReopen={vi.fn()} />);
        expect(screen.getByTestId('capa-follow-up')).toHaveTextContent('結案時未設定效果追蹤');
    });

    it('待追蹤：顯示倒數，填結果並選判定後才能登錄', () => {
        const onSubmit = vi.fn();
        render(<CapaFollowUpPanel followUp={pending} submitting={false} onSubmit={onSubmit} onReopen={vi.fn()} />);

        expect(screen.getByText('3 天後追蹤')).toBeInTheDocument();
        const submit = screen.getByRole('button', { name: '登錄追蹤結果' });
        expect(submit).toBeDisabled();

        fireEvent.change(screen.getByLabelText(/追蹤結果/), { target: { value: '  出貨 12 批無異常  ' } });
        expect(submit).toBeDisabled();
        fireEvent.click(screen.getByLabelText('有效'));
        fireEvent.click(submit);
        expect(onSubmit).toHaveBeenCalledWith('有效', '出貨 12 批無異常');
    });

    it('無結案權限時不顯示登錄表單', () => {
        auth.canClose = false;
        render(<CapaFollowUpPanel followUp={pending} submitting={false} onSubmit={vi.fn()} onReopen={vi.fn()} />);

        expect(screen.getByText('待具結案權限者登錄追蹤結果。')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: '登錄追蹤結果' })).not.toBeInTheDocument();
    });

    it('判定再發生時顯示結果並建議重新開啟', () => {
        const onReopen = vi.fn();
        render(<CapaFollowUpPanel
            followUp={{ due: '2027-03-19', verdict: '再發生', result: '客戶端再發 2 支', done_date: '2027-03-20', by: 'qc' }}
            submitting={false} onSubmit={vi.fn()} onReopen={onReopen} />);

        expect(screen.getByText('客戶端再發 2 支')).toBeInTheDocument();
        expect(screen.getByText('預定 2027-03-19，2027-03-20 由 qc 登錄')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: '重新開啟' }));
        expect(onReopen).toHaveBeenCalled();
    });

    it('判定有效時不顯示重新開啟', () => {
        render(<CapaFollowUpPanel
            followUp={{ due: '2027-03-19', verdict: '有效', result: '無再發', done_date: '2027-03-20', by: 'qc' }}
            submitting={false} onSubmit={vi.fn()} onReopen={vi.fn()} />);

        expect(screen.queryByRole('button', { name: '重新開啟' })).not.toBeInTheDocument();
    });
});
