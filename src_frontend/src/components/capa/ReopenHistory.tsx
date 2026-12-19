import { Alert } from 'react-bootstrap';

import type { CAPAReopenRecord } from '../../types';
import { formatDateTime as formatTime } from './capaTime';

/** 曾經重新開啟過的 CAPA，列出每次的時間、人員、原因與原結案日，讓後續處理的人知道為何重開。 */
const ReopenHistory = ({ history }: { history: CAPAReopenRecord[] }) => {
    if (history.length === 0) return null;
    return (
        <Alert variant="warning" className="py-2 small">
            <div className="fw-semibold mb-1">
                <i className="bi bi-arrow-counterclockwise me-1" />
                此 CAPA 曾重新開啟 {history.length} 次
            </div>
            <ul className="mb-0 ps-3">
                {history.map((h, i) => (
                    <li key={`${h.reopened_at ?? ''}-${i}`}>
                        {formatTime(h.reopened_at)}
                        {h.user && `（${h.user}）`}
                        {h.previous_close_date && `，原結案日 ${h.previous_close_date}`}
                        ：<span style={{ whiteSpace: 'pre-wrap' }}>{h.reason ?? '—'}</span>
                    </li>
                ))}
            </ul>
        </Alert>
    );
};

export default ReopenHistory;
