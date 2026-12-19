import { useState } from 'react';
import { Alert, Badge, Button, Collapse } from 'react-bootstrap';

import { useSimilarCapas } from '../../hooks/useCapa';
import type { CAPASimilarItem } from '../../types';
import { VERDICT_VARIANT } from './capaFollowUp';

export interface SimilarCapaPanelProps {
    capaId: number;
    /** 目前 CAPA 的建立時間，用來標示「之後發生」的同類問題 */
    createdAt?: string | null;
    /** 進行中預設展開；已結案預設收合 */
    defaultOpen: boolean;
}

const SOURCE_LABEL: Record<string, string> = { ncmr: 'NCMR', complaint: '客訴' };

const Field = ({ label, text }: { label: string; text: string | null }) => (
    <div>
        <span className="text-muted">{label}：</span>
        {text
            ? <span style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text}</span>
            : <span className="text-muted">（未填）</span>}
    </div>
);

const SimilarItem = ({ item, createdAt }: { item: CAPASimilarItem; createdAt?: string | null }) => {
    const later = !!(createdAt && item.created_at && item.created_at > createdAt.slice(0, 10));
    const recurred = item.status === '已結案' && !later;
    return (
        <li className="mb-2 pb-2 border-bottom" data-testid="similar-capa-item">
            <div className="d-flex flex-wrap align-items-center gap-1 mb-1">
                <a href={`/capa?openId=${item.id}`} target="_blank" rel="noreferrer" className="fw-semibold"
                    title="在新分頁開啟此 CAPA">
                    {item.no}
                </a>
                <Badge bg={item.status === '已結案' ? 'secondary' : 'primary'}>{item.status}</Badge>
                {later && <Badge bg="info" text="dark">之後發生</Badge>}
                {item.follow_up_verdict && (
                    <Badge bg={VERDICT_VARIANT[item.follow_up_verdict] ?? 'secondary'}>
                        追蹤：{item.follow_up_verdict}
                    </Badge>
                )}
                <span className="text-muted">
                    {SOURCE_LABEL[item.source_type]} {item.source_no ?? ''}・{item.party ?? '—'}
                    ・開立 {item.created_at ?? '—'}
                    {item.close_date && `・結案 ${item.close_date}`}
                </span>
            </div>
            <div className="mb-1">
                {item.reasons.map(r => (
                    <Badge key={r} bg="light" text="dark" className="border me-1">{r}</Badge>
                ))}
                <span className="text-muted">
                    {[item.material, item.spec, item.defect_category].filter(Boolean).join('／')}
                </span>
            </div>
            {item.description && <Field label="問題" text={item.description} />}
            <Field label="根本原因" text={item.root_cause} />
            <Field label="對策" text={item.action} />
            {recurred && (
                <div className="text-danger mt-1">
                    <i className="bi bi-exclamation-triangle me-1" />
                    此同類問題已結案卻再次發生，請確認當時的對策是否有效、是否需擴大處理。
                </div>
            )}
        </li>
    );
};

/** 同類問題提示：列出來源單特徵相同的其他 CAPA，參考當時的根本原因與對策。 */
const SimilarCapaPanel = ({ capaId, createdAt, defaultOpen }: SimilarCapaPanelProps) => {
    const { data: items = [] } = useSimilarCapas(capaId);
    const [open, setOpen] = useState(defaultOpen);
    if (items.length === 0) return null;

    const recurredCount = items.filter(
        i => i.status === '已結案' && !(createdAt && i.created_at && i.created_at > createdAt.slice(0, 10)),
    ).length;

    return (
        <Alert variant="info" className="py-2 small" data-testid="similar-capa-panel">
            <div className="d-flex align-items-center">
                <span className="fw-semibold flex-grow-1">
                    <i className="bi bi-diagram-3 me-1" />
                    曾有 {items.length} 件同類問題
                    {recurredCount > 0 && `（其中 ${recurredCount} 件結案後又再發生）`}
                    ，可參考當時的根本原因與對策
                </span>
                <Button variant="link" size="sm" className="p-0" onClick={() => setOpen(o => !o)}
                    aria-expanded={open} aria-controls={`similar-capa-${capaId}`}>
                    {open ? '收合' : '展開'}
                </Button>
            </div>
            <Collapse in={open}>
                <div id={`similar-capa-${capaId}`}>
                    <ul className="list-unstyled mb-0 mt-2">
                        {items.map(item => <SimilarItem key={item.id} item={item} createdAt={createdAt} />)}
                    </ul>
                    <div className="text-muted">
                        判斷方式：來源單的廠商／客戶、材質、規格、不良類別至少兩項相同，且含不良類別或規格。
                    </div>
                </div>
            </Collapse>
        </Alert>
    );
};

export default SimilarCapaPanel;
