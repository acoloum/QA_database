import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import ToleranceAttachments from './ToleranceAttachments';

const mutateAsync = vi.fn();

vi.mock('../../hooks/useAttachment', () => ({
    useUploadAttachment: () => ({ mutateAsync, isPending: false }),
}));

vi.mock('../common/AttachmentList', () => ({
    default: ({ entityType, entityId, canDelete }: { entityType: string; entityId: number; canDelete?: boolean }) => (
        <div>附件清單 {entityType}#{entityId} {canDelete ? '可刪除' : '唯讀'}</div>
    ),
}));

const pick = (file: File) => {
    const input = screen.getByTestId('attachment-file-input') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });
};

describe('ToleranceAttachments', () => {
    beforeEach(() => {
        mutateAsync.mockReset();
        mutateAsync.mockResolvedValue({});
    });

    it('編輯模式顯示附件清單與上傳按鍵，只接受 PDF 與圖片', () => {
        render(<ToleranceAttachments toleranceId={7} editable />);

        expect(screen.getByText('附件清單 tolerance#7 可刪除')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /上傳圖面／規格/ })).toBeInTheDocument();
        expect(screen.getByTestId('attachment-file-input')).toHaveAttribute(
            'accept',
            'application/pdf,image/jpeg,image/png,image/gif',
        );
    });

    it('選 PDF 會以 tolerance 實體上傳', () => {
        render(<ToleranceAttachments toleranceId={7} editable />);

        const file = new File(['%PDF'], '圖面.pdf', { type: 'application/pdf' });
        pick(file);

        expect(mutateAsync).toHaveBeenCalledWith(
            expect.objectContaining({ file, entity_type: 'tolerance', entity_id: 7 }),
        );
    });

    it('選 Excel 會被擋下並提示可接受的類型', () => {
        render(<ToleranceAttachments toleranceId={7} editable />);

        pick(new File(['x'], '規格.xlsx', {
            type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        }));

        expect(mutateAsync).not.toHaveBeenCalled();
        expect(screen.getByText(/僅接受 PDF\/JPG\/PNG\/GIF/)).toBeInTheDocument();
    });

    it('查看模式只顯示唯讀清單，沒有上傳按鍵', () => {
        render(<ToleranceAttachments toleranceId={7} />);

        expect(screen.getByText('附件清單 tolerance#7 唯讀')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /上傳/ })).not.toBeInTheDocument();
    });

    it('尚未存檔時提示先儲存', () => {
        render(<ToleranceAttachments toleranceId={null} editable />);

        expect(screen.getByText(/請先儲存公差資料/)).toBeInTheDocument();
        expect(screen.queryByRole('button')).not.toBeInTheDocument();
    });
});
