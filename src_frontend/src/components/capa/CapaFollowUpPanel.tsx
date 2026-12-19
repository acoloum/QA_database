import { useState } from 'react';
import { Alert, Badge, Button, Card, Form, Spinner } from 'react-bootstrap';

import PermissionAction from '../PermissionAction';
import { useAuth } from '../../context/useAuth';
import type { CAPAFollowUp } from '../../types';
import {
    FOLLOW_UP_RESULT_MAX, FOLLOW_UP_VERDICTS, VERDICT_VARIANT, followUpBadge, localToday,
    type FollowUpVerdict,
} from './capaFollowUp';

export interface CapaFollowUpPanelProps {
    followUp?: CAPAFollowUp | null;
    submitting: boolean;
    onSubmit: (verdict: FollowUpVerdict, result: string) => void;
    onReopen: () => void;
}

/** 距追蹤日天數（以本地日期計算，僅供顯示） */
const daysUntil = (due: string) => {
    const toUtc = (iso: string) => {
        const [y, m, d] = iso.split('-').map(Number);
        return Date.UTC(y, m - 1, d);
    };
    return Math.round((toUtc(due) - toUtc(localToday())) / 86_400_000);
};

/** 已結案 CAPA 的效果追蹤：顯示追蹤日、登錄結果；判定再發生時建議重新開啟。 */
const CapaFollowUpPanel = ({ followUp, submitting, onSubmit, onReopen }: CapaFollowUpPanelProps) => {
    const { hasPermission } = useAuth();
    const [verdict, setVerdict] = useState<FollowUpVerdict | ''>('');
    const [result, setResult] = useState('');

    if (!followUp?.due) {
        return (
            <div className="small text-muted mt-2" data-testid="capa-follow-up">
                結案時未設定效果追蹤。
            </div>
        );
    }

    if (followUp.done_date) {
        return (
            <Card className="mt-2" data-testid="capa-follow-up">
                <Card.Header className="py-2 small fw-semibold">
                    效果追蹤
                    <Badge bg={VERDICT_VARIANT[followUp.verdict ?? ''] ?? 'secondary'} className="ms-2">
                        {followUp.verdict}
                    </Badge>
                </Card.Header>
                <Card.Body className="py-2 small">
                    <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{followUp.result}</div>
                    <div className="text-muted mt-1">
                        預定 {followUp.due}，{followUp.done_date} 由 {followUp.by ?? '—'} 登錄
                    </div>
                    {followUp.verdict === '再發生' && (
                        <Alert variant="warning" className="py-2 mt-2 mb-0 d-flex align-items-center gap-2">
                            <span className="flex-grow-1">追蹤判定為再發生，建議重新開啟此 CAPA 檢討根本原因與對策。</span>
                            <PermissionAction permission="capa.close" reasonDisplay="tooltip">
                                <Button size="sm" variant="outline-warning" onClick={onReopen}>
                                    <i className="bi bi-arrow-counterclockwise me-1" />重新開啟
                                </Button>
                            </PermissionAction>
                        </Alert>
                    )}
                </Card.Body>
            </Card>
        );
    }

    const badge = followUpBadge(daysUntil(followUp.due));
    const trimmed = result.trim();
    const tooLong = result.length > FOLLOW_UP_RESULT_MAX;
    const canRecord = hasPermission('capa.close');

    return (
        <Card className="mt-2" data-testid="capa-follow-up">
            <Card.Header className="py-2 small fw-semibold">
                效果追蹤：{followUp.due}
                {badge && (
                    <Badge bg={badge.variant} text={badge.variant === 'warning' ? 'dark' : undefined} className="ms-2">
                        {badge.label}
                    </Badge>
                )}
            </Card.Header>
            <Card.Body className="py-2">
                {!canRecord ? (
                    <div className="small text-muted">待具結案權限者登錄追蹤結果。</div>
                ) : (
                    <>
                        <Form.Group controlId="capa-follow-up-result" className="mb-2">
                            <Form.Label className="small fw-semibold mb-1">
                                追蹤結果 <span className="text-danger">*</span>
                            </Form.Label>
                            <Form.Control
                                as="textarea"
                                rows={3}
                                value={result}
                                onChange={e => setResult(e.target.value)}
                                isInvalid={tooLong}
                                placeholder="例：結案後 3 個月出貨 12 批，客戶端與廠內均無同類不良"
                            />
                            <Form.Control.Feedback type="invalid">
                                追蹤結果不可超過 {FOLLOW_UP_RESULT_MAX} 字
                            </Form.Control.Feedback>
                        </Form.Group>
                        <div className="d-flex align-items-center gap-3">
                            <span className="small fw-semibold">判定</span>
                            {FOLLOW_UP_VERDICTS.map(v => (
                                <Form.Check
                                    key={v}
                                    inline
                                    type="radio"
                                    id={`capa-follow-up-verdict-${v}`}
                                    name="capa-follow-up-verdict"
                                    label={v}
                                    checked={verdict === v}
                                    onChange={() => setVerdict(v)}
                                />
                            ))}
                            <Button
                                size="sm"
                                className="ms-auto"
                                disabled={!verdict || !trimmed || tooLong || submitting}
                                onClick={() => verdict && onSubmit(verdict, trimmed)}
                            >
                                {submitting && <Spinner size="sm" animation="border" className="me-1" />}
                                登錄追蹤結果
                            </Button>
                        </div>
                    </>
                )}
            </Card.Body>
        </Card>
    );
};

export default CapaFollowUpPanel;
