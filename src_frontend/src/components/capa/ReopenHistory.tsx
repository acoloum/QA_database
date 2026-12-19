import { Alert } from 'react-bootstrap';

import type { CAPAReopenRecord } from '../../types';

/** 重新開啟時間只顯示到分鐘（本地時間） */
const formatTime = (iso: string | null) => {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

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
