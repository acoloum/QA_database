import { Alert, Badge, Button, Modal, Spinner, Table } from 'react-bootstrap';

import { useCapaHistory } from '../../hooks/useCapa';
import type { CAPAHistoryEntry } from '../../types';
import { formatDateTime } from './capaTime';

const ACTION_VARIANT: Record<string, string> = {
    update: 'secondary',
    close: 'success',
    reopen: 'warning',
    create: 'primary',
    delete: 'danger',
};

const EMPTY = <span className="text-muted">（空白）</span>;

const Value = ({ text }: { text: string }) => (
    text ? <span style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text}</span> : EMPTY
);

const HistoryItem = ({ entry }: { entry: CAPAHistoryEntry }) => (
    <li className="mb-3" data-testid="capa-history-entry">
        <div className="small mb-1">
            <Badge bg={ACTION_VARIANT[entry.action] ?? 'secondary'} text={entry.action === 'reopen' ? 'dark' : undefined}
                className="me-2">
                {entry.action_label}
            </Badge>
            {entry.step && <span className="fw-semibold me-2">{entry.step}</span>}
            <span className="text-muted">{formatDateTime(entry.at)}</span>
            {entry.user && <span className="text-muted ms-2">{entry.user}</span>}
        </div>
        {entry.note && (
            <div className="small ps-2 border-start">
                {entry.action === 'reopen' ? '原因：' : ''}<Value text={entry.note} />
            </div>
        )}
        {entry.changes.length > 0 && (
            <Table size="sm" bordered className="small mb-0">
                <thead className="table-light">
                    <tr>
                        <th style={{ width: '22%' }}>欄位</th>
                        <th style={{ width: '39%' }}>改前</th>
                        <th style={{ width: '39%' }}>改後</th>
                    </tr>
                </thead>
                <tbody>
                    {entry.changes.map(c => (
                        <tr key={c.field}>
                            <td>{c.label}</td>
                            <td><Value text={c.old} /></td>
                            <td><Value text={c.new} /></td>
                        </tr>
                    ))}
                </tbody>
            </Table>
        )}
    </li>
);

export interface CapaHistoryDialogProps {
    show: boolean;
    capaId: number;
    capaNo: string;
    onHide: () => void;
}

/** CAPA 異動紀錄：步驟修改（改前／改後）、結案、重新開啟，新到舊。 */
const CapaHistoryDialog = ({ show, capaId, capaNo, onHide }: CapaHistoryDialogProps) => {
    const { data = [], isLoading, isError } = useCapaHistory(capaId, show);

    return (
        <Modal show={show} onHide={onHide} size="lg" scrollable centered>
            <Modal.Header closeButton>
                <Modal.Title className="fs-5">異動紀錄 — CAPA {capaNo}</Modal.Title>
            </Modal.Header>
            <Modal.Body>
                {isLoading ? (
                    <div className="text-center py-4"><Spinner animation="border" size="sm" /></div>
                ) : isError ? (
                    <Alert variant="danger" className="py-2 small">異動紀錄載入失敗</Alert>
                ) : data.length === 0 ? (
                    <div className="text-muted small">
                        尚無異動紀錄（此功能上線前的修改未記錄）。
                    </div>
                ) : (
                    <ul className="list-unstyled mb-0">
                        {data.map(entry => <HistoryItem key={entry.id} entry={entry} />)}
                    </ul>
                )}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide}>關閉</Button>
            </Modal.Footer>
        </Modal>
    );
};

export default CapaHistoryDialog;
