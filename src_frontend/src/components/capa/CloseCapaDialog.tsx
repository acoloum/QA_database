import { Alert, Button, Modal, Spinner } from 'react-bootstrap';

export interface CloseCapaDialogProps {
    show: boolean;
    capaNo: string;
    leaderName?: string | null;
    sourceType: string;
    linkedComplaintCount: number;
    confirmation: string;
    /** 尚未儲存的步驟名稱（D8 效果確認會隨結案送出，不列入） */
    unsavedSteps: string[];
    submitting: boolean;
    onCancel: () => void;
    onConfirm: () => void;
}

/** 結案前確認：摘要負責人、效果確認與來源單連動，並提醒未儲存的步驟。 */
const CloseCapaDialog = ({
    show, capaNo, leaderName, sourceType, linkedComplaintCount, confirmation,
    unsavedSteps, submitting, onCancel, onConfirm,
}: CloseCapaDialogProps) => {
    const sourceEffect = sourceType === 'ncmr'
        ? '來源 NCMR 會改為「矯正完成」。'
        : sourceType === 'complaint'
            ? `來源客訴${linkedComplaintCount > 1 ? `及共用此 CAPA 的客訴（共 ${linkedComplaintCount} 張）` : ''}會改為「已結案」。`
            : null;

    return (
        <Modal show={show} onHide={onCancel} centered backdrop="static">
            <Modal.Header closeButton={!submitting}>
                <Modal.Title className="fs-5">確認結案 CAPA {capaNo}</Modal.Title>
            </Modal.Header>
            <Modal.Body>
                {unsavedSteps.length > 0 && (
                    <Alert variant="danger" className="py-2 small" data-testid="close-unsaved-warning">
                        <i className="bi bi-exclamation-octagon-fill me-1" />
                        以下步驟有尚未儲存的修改：<strong>{unsavedSteps.join('、')}</strong>。
                        結案只會採用已儲存的內容，這些修改將不會保留；請先取消並儲存。
                    </Alert>
                )}
                <dl className="row small mb-2">
                    <dt className="col-3 text-muted fw-normal">負責人</dt>
                    <dd className="col-9">{leaderName || <span className="text-muted">（未指定）</span>}</dd>
                    <dt className="col-3 text-muted fw-normal">效果確認</dt>
                    <dd className="col-9" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                        {confirmation.trim()}
                    </dd>
                </dl>
                <Alert variant="secondary" className="py-2 small mb-0">
                    結案後各步驟鎖定為唯讀。{sourceEffect}
                    如需修改，可由具結案權限者「重新開啟」並填寫原因。
                </Alert>
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onCancel} disabled={submitting}>取消</Button>
                <Button
                    variant={unsavedSteps.length > 0 ? 'outline-danger' : 'danger'}
                    onClick={onConfirm}
                    disabled={submitting}
                >
                    {submitting
                        ? <><Spinner size="sm" animation="border" className="me-1" />結案中…</>
                        : <><i className="bi bi-lock-fill me-1" />{unsavedSteps.length > 0 ? '仍要結案' : '確認結案'}</>}
                </Button>
            </Modal.Footer>
        </Modal>
    );
};

export default CloseCapaDialog;
