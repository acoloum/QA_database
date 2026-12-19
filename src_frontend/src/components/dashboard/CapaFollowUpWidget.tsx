import { Badge, Card, Spinner, Table } from 'react-bootstrap';
import { useNavigate } from 'react-router';

import { useCapaFollowUpsDue } from '../../hooks/useCapa';
import { FOLLOW_UP_REMIND_DAYS, followUpBadge } from '../capa/capaFollowUp';

/** 已結案 CAPA 的效果追蹤提醒：追蹤日在 7 天內或已逾期、尚未登錄結果。 */
const CapaFollowUpWidget = () => {
    const { data: capas = [], isLoading } = useCapaFollowUpsDue();
    const navigate = useNavigate();
    const overdue = capas.filter(c => (c.days_to_follow_up ?? 0) < 0).length;

    return (
        <Card className="h-100 shadow-sm">
            <Card.Header className="d-flex justify-content-between align-items-center py-2">
                <span className="fw-semibold">
                    <i className="bi bi-search-heart me-2 text-primary" />
                    待效果追蹤 CAPA
                </span>
                <Badge bg={overdue > 0 ? 'danger' : capas.length > 0 ? 'warning' : 'success'}
                    text={overdue === 0 && capas.length > 0 ? 'dark' : undefined}>
                    {capas.length} 筆
                </Badge>
            </Card.Header>

            <Card.Body className="p-0" style={{ maxHeight: '280px', overflowY: 'auto' }}>
                {isLoading ? (
                    <div className="text-center py-4">
                        <Spinner animation="border" size="sm" className="me-2" />
                        <span className="text-muted small">載入中…</span>
                    </div>
                ) : capas.length === 0 ? (
                    <div className="text-center py-4 text-muted small">
                        <i className="bi bi-check-circle fs-3 d-block mb-2 text-success" />
                        {FOLLOW_UP_REMIND_DAYS} 天內沒有需要追蹤的 CAPA
                    </div>
                ) : (
                    <Table size="sm" hover className="mb-0">
                        <thead className="table-light sticky-top">
                            <tr>
                                <th>單號</th>
                                <th>負責人</th>
                                <th>追蹤日</th>
                            </tr>
                        </thead>
                        <tbody>
                            {capas.map(c => {
                                const badge = followUpBadge(c.days_to_follow_up);
                                return (
                                    <tr
                                        key={c.id}
                                        role="button"
                                        title="開啟此 CAPA 登錄追蹤結果"
                                        onClick={() => navigate(`/capa?openId=${c.id}`)}
                                    >
                                        <td className="small fw-semibold">{c.no}</td>
                                        <td className="small">{c.owner || '—'}</td>
                                        <td className="small">
                                            {c.follow_up_due}
                                            {badge && (
                                                <Badge bg={badge.variant} className="ms-1"
                                                    text={badge.variant === 'warning' ? 'dark' : undefined}>
                                                    {badge.label}
                                                </Badge>
                                            )}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </Table>
                )}
            </Card.Body>
        </Card>
    );
};

export default CapaFollowUpWidget;
