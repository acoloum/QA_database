import { useState } from 'react';
import { Alert, Button, Form, Modal, Spinner } from 'react-bootstrap';

// 與後端 REOPEN_REASON_MAX 一致
export const REOPEN_REASON_MAX = 500;

export interface ReopenCapaDialogProps {
    show: boolean;
    capaNo: string;
    submitting: boolean;
    onCancel: () => void;
    onConfirm: (reason: string) => void;
}

/** 已結案 CAPA 重新開啟：須填原因，送出後清除 D8 並讓來源單回到處理中。 */
const ReopenCapaDialog = ({ show, capaNo, submitting, onCancel, onConfirm }: ReopenCapaDialogProps) => {
    const [reason, setReason] = useState('');
    const trimmed = reason.trim();
    const tooLong = reason.length > REOPEN_REASON_MAX;

    // 關閉動畫結束後清空，送出成功或取消後再開都從空白開始
    return (
        <Modal show={show} onHide={onCancel} onExited={() => setReason('')} centered backdrop="static">
            <Modal.Header closeButton>
                <Modal.Title className="fs-5">重新開啟 CAPA {capaNo}</Modal.Title>
            </Modal.Header>
            <Modal.Body>
                <Alert variant="warning" className="py-2 small">
                    <i className="bi bi-exclamation-triangle me-1" />
                    重新開啟後會清除 D8 結案確認與結案日期，來源 NCMR（矯正完成）或客訴（已結案）會退回處理中。
                    其他步驟內容保留，修正後需重新結案。
                </Alert>
                <Form.Group controlId="capa-reopen-reason">
                    <Form.Label className="fw-semibold">
                        重新開啟原因 <span className="text-danger">*</span>
                    </Form.Label>
                    <Form.Control
                        as="textarea"
                        rows={3}
                        value={reason}
                        onChange={e => setReason(e.target.value)}
                        isInvalid={tooLong}
                        placeholder="例：客戶端再次發生同樣不良、對策驗證資料有誤需補正…"
                        autoFocus
                    />
                    <Form.Control.Feedback type="invalid">
                        原因不可超過 {REOPEN_REASON_MAX} 字
                    </Form.Control.Feedback>
                    <Form.Text className="text-muted">{reason.length}／{REOPEN_REASON_MAX}</Form.Text>
                </Form.Group>
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onCancel} disabled={submitting}>取消</Button>
                <Button
                    variant="warning"
                    onClick={() => onConfirm(trimmed)}
                    disabled={!trimmed || tooLong || submitting}
                >
                    {submitting && <Spinner size="sm" animation="border" className="me-1" />}
                    確認重新開啟
                </Button>
            </Modal.Footer>
        </Modal>
    );
};

export default ReopenCapaDialog;
