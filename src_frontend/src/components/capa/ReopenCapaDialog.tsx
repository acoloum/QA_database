import CapaReasonDialog, { CAPA_REASON_MAX } from './CapaReasonDialog';

// 與後端 REOPEN_REASON_MAX 一致
export const REOPEN_REASON_MAX = CAPA_REASON_MAX;

export interface ReopenCapaDialogProps {
    show: boolean;
    capaNo: string;
    submitting: boolean;
    onCancel: () => void;
    onConfirm: (reason: string) => void;
}

/** 已結案 CAPA 重新開啟：須填原因，送出後清除 D8 並讓來源單回到處理中。 */
const ReopenCapaDialog = ({ show, capaNo, submitting, onCancel, onConfirm }: ReopenCapaDialogProps) => (
    <CapaReasonDialog
        show={show}
        title={`重新開啟 CAPA ${capaNo}`}
        warning={<>
            重新開啟後會清除 D8 效果確認與結案日期，來源 NCMR（矯正完成）或客訴（已結案）會退回處理中。
            其他步驟內容保留，修正後需重新結案。
        </>}
        reasonLabel="重新開啟原因"
        placeholder="例：客戶端再次發生同樣不良、對策驗證資料有誤需補正…"
        confirmLabel="確認重新開啟"
        confirmVariant="warning"
        controlId="capa-reopen-reason"
        submitting={submitting}
        onCancel={onCancel}
        onConfirm={onConfirm}
    />
);

export default ReopenCapaDialog;
