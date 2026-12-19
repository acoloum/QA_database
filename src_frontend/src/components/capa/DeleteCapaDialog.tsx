import CapaReasonDialog from './CapaReasonDialog';

export interface DeleteCapaDialogProps {
    show: boolean;
    capaNo: string;
    /** 'ncmr' 或 'complaint'，用來說明哪張來源單會退回 */
    sourceType: string;
    submitting: boolean;
    onCancel: () => void;
    onConfirm: (reason: string) => void;
}

/** 刪除進行中的 CAPA：須填原因（寫入稽核），並說明來源單與橫展任務會怎麼處理。 */
const DeleteCapaDialog = ({ show, capaNo, sourceType, submitting, onCancel, onConfirm }: DeleteCapaDialogProps) => (
    <CapaReasonDialog
        show={show}
        title={`刪除 CAPA ${capaNo}`}
        warning={<>
            刪除後來源{sourceType === 'complaint' ? '客訴' : ' NCMR '}會退回「待處理」，可再重新開立 CAPA；
            未開始的橫展任務一併刪除。有進行中的橫展任務時無法刪除，請先完成或豁免。
        </>}
        reasonLabel="刪除原因"
        placeholder="例：重複開立、開錯來源單…"
        confirmLabel="確認刪除"
        confirmVariant="danger"
        controlId="capa-delete-reason"
        submitting={submitting}
        onCancel={onCancel}
        onConfirm={onConfirm}
    />
);

export default DeleteCapaDialog;
