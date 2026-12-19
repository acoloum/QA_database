import { useState, type ReactNode } from 'react';
import { Alert, Button, Form, Modal, Spinner } from 'react-bootstrap';

// 與後端 REOPEN_REASON_MAX／DELETE_REASON_MAX 一致
export const CAPA_REASON_MAX = 500;

export interface CapaReasonDialogProps {
    show: boolean;
    title: string;
    /** 視窗上方的警告說明 */
    warning: ReactNode;
    reasonLabel: string;
    placeholder: string;
    confirmLabel: string;
    confirmVariant: 'warning' | 'danger';
    controlId: string;
    submitting: boolean;
    onCancel: () => void;
    onConfirm: (reason: string) => void;
}

/** 須填原因才能送出的 CAPA 操作（重新開啟、刪除）共用視窗。 */
const CapaReasonDialog = ({
    show, title, warning, reasonLabel, placeholder, confirmLabel, confirmVariant, controlId,
    submitting, onCancel, onConfirm,
}: CapaReasonDialogProps) => {
    const [reason, setReason] = useState('');
    const trimmed = reason.trim();
    const tooLong = reason.length > CAPA_REASON_MAX;

    // 關閉動畫結束後清空，送出成功或取消後再開都從空白開始
    return (
        <Modal show={show} onHide={onCancel} onExited={() => setReason('')} centered backdrop="static">
            <Modal.Header closeButton>
                <Modal.Title className="fs-5">{title}</Modal.Title>
            </Modal.Header>
            <Modal.Body>
                <Alert variant="warning" className="py-2 small">
                    <i className="bi bi-exclamation-triangle me-1" />
                    {warning}
                </Alert>
                <Form.Group controlId={controlId}>
                    <Form.Label className="fw-semibold">
                        {reasonLabel} <span className="text-danger">*</span>
                    </Form.Label>
                    <Form.Control
                        as="textarea"
                        rows={3}
                        value={reason}
                        onChange={e => setReason(e.target.value)}
                        isInvalid={tooLong}
                        placeholder={placeholder}
                        autoFocus
                    />
                    <Form.Control.Feedback type="invalid">
                        原因不可超過 {CAPA_REASON_MAX} 字
                    </Form.Control.Feedback>
                    <Form.Text className="text-muted">{reason.length}／{CAPA_REASON_MAX}</Form.Text>
                </Form.Group>
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onCancel} disabled={submitting}>取消</Button>
                <Button
                    variant={confirmVariant}
                    onClick={() => onConfirm(trimmed)}
                    disabled={!trimmed || tooLong || submitting}
                >
                    {submitting && <Spinner size="sm" animation="border" className="me-1" />}
                    {confirmLabel}
                </Button>
            </Modal.Footer>
        </Modal>
    );
};

export default CapaReasonDialog;
