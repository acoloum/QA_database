import { useState, useEffect } from 'react';
import { Container, Card, Table, Badge, Button, Form, Row, Col, ProgressBar } from 'react-bootstrap';
import { useNavigate, useSearchParams } from 'react-router';
import {
    useCapaList,
    useDeleteCapa,
    CAPA_SEVERITY_VARIANT,
    CAPA_STATUS_VARIANT,
} from '../../hooks/useCapa';
import CAPAModal from '../../components/capa/CAPAModal';
import DeleteCapaDialog from '../../components/capa/DeleteCapaDialog';
import PaginationBar from '../../components/common/PaginationBar';
import type { CAPAListItem } from '../../types';
import {
    OPEN_PARAMS, applyCapaFilters, clearCapaFilters, deadlineBadge, parseCapaOpenId, readCapaFilters,
    type CapaFilters,
} from './capaPageUtils';
import { useAuth } from '../../context/useAuth';
import { useInspectors } from '../../hooks/useInspectors';
import { VERDICT_VARIANT, followUpBadge } from '../../components/capa/capaFollowUp';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import PermissionAction from '../../components/PermissionAction';
import QueryErrorAlert from '../../components/common/QueryErrorAlert';
import ExportExcelButton from '../../components/common/ExportExcelButton';
import { useListExport } from '../../hooks/useListExport';

const PAGE_SIZE = 20;

/** 目標結案日：逾期標紅並顯示天數，7 天內到期標黃 */
/** 狀態欄：已結案者附上效果追蹤提示（待追蹤天數或追蹤判定） */
const StatusCell = ({ item }: { item: CAPAListItem }) => {
    const pending = followUpBadge(item.days_to_follow_up);
    return (
        <div className="d-flex flex-wrap gap-1">
            <Badge bg={CAPA_STATUS_VARIANT[item.status] ?? 'secondary'}>{item.status}</Badge>
            {pending && (
                <Badge bg={pending.variant} text={pending.variant === 'warning' ? 'dark' : undefined}
                    title={`效果追蹤日：${item.follow_up_due}`}>
                    {pending.label}
                </Badge>
            )}
            {item.follow_up_verdict && (
                <Badge bg={VERDICT_VARIANT[item.follow_up_verdict] ?? 'secondary'} title="效果追蹤判定">
                    追蹤：{item.follow_up_verdict}
                </Badge>
            )}
        </div>
    );
};

const DeadlineCell = ({ deadline, days }: { deadline?: string | null; days?: number | null }) => {
    const badge = deadlineBadge(days);
    return (
        <>
            <span className={badge?.variant === 'danger' ? 'text-danger fw-semibold' : undefined}>
                {deadline ?? '—'}
            </span>
            {badge && (
                <Badge bg={badge.variant} text={badge.variant === 'warning' ? 'dark' : undefined} className="ms-1">
                    {badge.label}
                </Badge>
            )}
        </>
    );
};

const CAPAPage = () => {
    const navigate = useNavigate();
    const [searchParams, setSearchParams] = useSearchParams();
    const initialOpenId = parseCapaOpenId(searchParams);
    const { user } = useAuth();
    const myInspectorId = user?.inspector_id ?? null;
    const { data: inspectors = [] } = useInspectors();

    // 篩選條件存在網址上：換頁回來、重新整理或分享連結都會保留（以 replace 更新，不塞爆上一頁紀錄）
    const filters = readCapaFilters(searchParams);
    const { sourceType, status: statusFilter, dateFrom, dateTo, keyword, rigor, severity,
        leader, overdue: overdueOnly, page } = filters;
    const updateFilters = (patch: Partial<CapaFilters>) =>
        setSearchParams(prev => applyCapaFilters(prev, patch), { replace: true });
    const setPage = (p: number) => updateFilters({ page: p });
    // 關鍵字防抖：輸入框即時顯示，停止輸入後才送出查詢
    const debouncedKeyword = useDebouncedValue(keyword.trim());
    // 「我負責的」需要帳號有對應品管人員；沒有時不套用
    const leaderId = leader === 'me' ? myInspectorId : (Number(leader) || null);

    // Modal
    const [showModal, setShowModal] = useState(initialOpenId !== null);
    const [editId,    setEditId]    = useState<number | null>(
        initialOpenId
    );
    // 關閉時保留目標單據，淡出動畫期間標題不會變空白
    const [deleteTarget, setDeleteTarget] = useState<CAPAListItem | null>(null);
    const [showDelete, setShowDelete] = useState(false);

    // URL 參數觸發開啟（來自 NCMR / 客訴頁開立後跳轉）
    useEffect(() => {
        const openId = parseCapaOpenId(searchParams);
        const hasOpenParam = searchParams.has('editId') || searchParams.has('openId');
        if (openId !== null) {
            queueMicrotask(() => {
                setEditId(openId);
                setShowModal(true);
            });
        }
        if (hasOpenParam) {
            // 只拿掉開啟用的參數，篩選條件保留
            setSearchParams(prev => {
                const next = new URLSearchParams(prev);
                OPEN_PARAMS.forEach(p => next.delete(p));
                return next;
            }, { replace: true });
        }
    }, [searchParams, setSearchParams]);

    const params = {
        source_type: sourceType  || undefined,
        status:      statusFilter || undefined,
        date_from:   dateFrom    || undefined,
        date_to:     dateTo      || undefined,
        q:           debouncedKeyword || undefined,
        rigor:       rigor       || undefined,
        severity:    severity    || undefined,
        overdue:     overdueOnly ? '1' as const : undefined,
        leader_id:   leaderId ?? undefined,
        page,
        per_page: PAGE_SIZE,
    };

    const { data, isLoading, isError, refetch } = useCapaList(params);
    // 匯出沿用列表的篩選條件，分頁參數在送出時清掉
    const exportMutation = useListExport<Partial<typeof params>>('/capas/export', '矯正措施清單');
    const deleteMutation      = useDeleteCapa();
    const capas               = data?.data ?? [];
    const totalPages          = Math.ceil((data?.total ?? 0) / PAGE_SIZE);

    const handleEdit   = (item: CAPAListItem) => { setEditId(item.id); setShowModal(true); };
    const handleDelete = (item: CAPAListItem) => { setDeleteTarget(item); setShowDelete(true); };
    const handleReset = () => setSearchParams(prev => clearCapaFilters(prev), { replace: true });

    return (
        <Container fluid className="py-4">
            <div className="d-flex justify-content-between align-items-center mb-4">
                <h4 className="mb-0">
                    <i className="bi bi-shield-check me-2 text-primary" />
                    異常矯正措施（CAPA）
                </h4>
                <div className="d-flex gap-2">
                    <Button variant="outline-secondary" size="sm" onClick={() => navigate('/')}>
                        <i className="bi bi-arrow-left me-1" />
                        回首頁
                    </Button>
                    <ExportExcelButton
                        size="sm"
                        onClick={() => exportMutation.mutate({ ...params, page: undefined, per_page: undefined })}
                        isExporting={exportMutation.isPending}
                        disabled={(data?.total ?? 0) === 0}
                    />
                    <span className="small text-muted align-self-center">
                        <i className="bi bi-info-circle me-1" />
                        CAPA 請從 NCMR 或客訴頁面開立
                    </span>
                </div>
            </div>

            {/* 篩選列 */}
            <Card className="mb-3 shadow-sm">
                <Card.Body className="py-2">
                    <Row className="g-2 align-items-end">
                        <Col xs={12} md={4}>
                            <Form.Label htmlFor="capa-keyword" className="small mb-1">關鍵字</Form.Label>
                            <Form.Control
                                id="capa-keyword"
                                size="sm"
                                type="search"
                                maxLength={100}
                                placeholder="8D 單號、來源單號、廠商／客戶、不良描述、負責人"
                                value={keyword}
                                onChange={e => updateFilters({ keyword: e.target.value })}
                            />
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">來源類型</Form.Label>
                            <Form.Select size="sm" value={sourceType}
                                onChange={e => updateFilters({ sourceType: e.target.value })}>
                                <option value="">全部</option>
                                <option value="ncmr">NCMR</option>
                                <option value="complaint">客訴</option>
                            </Form.Select>
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">狀態</Form.Label>
                            <Form.Select size="sm" value={statusFilter}
                                onChange={e => updateFilters({ status: e.target.value })}>
                                <option value="">全部</option>
                                <option value="進行中">進行中</option>
                                <option value="已結案">已結案</option>
                            </Form.Select>
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">嚴格度</Form.Label>
                            <Form.Select size="sm" value={rigor} aria-label="嚴格度"
                                onChange={e => updateFilters({ rigor: e.target.value })}>
                                <option value="">全部</option>
                                <option value="完整8D">完整8D</option>
                                <option value="簡化5D">簡化5D</option>
                            </Form.Select>
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">嚴重度</Form.Label>
                            <Form.Select size="sm" value={severity} aria-label="嚴重度"
                                onChange={e => updateFilters({ severity: e.target.value })}>
                                <option value="">全部</option>
                                <option value="Critical">Critical</option>
                                <option value="Major">Major</option>
                                <option value="Minor">Minor</option>
                            </Form.Select>
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">建立日期（起）</Form.Label>
                            <Form.Control type="date" size="sm" value={dateFrom}
                                onChange={e => updateFilters({ dateFrom: e.target.value })} />
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label className="small mb-1">建立日期（迄）</Form.Label>
                            <Form.Control type="date" size="sm" value={dateTo}
                                onChange={e => updateFilters({ dateTo: e.target.value })} />
                        </Col>
                        <Col xs={6} md={2}>
                            <Form.Label htmlFor="capa-leader" className="small mb-1">負責人</Form.Label>
                            <Form.Select id="capa-leader" size="sm"
                                value={leader === 'me' && !myInspectorId ? '' : leader}
                                onChange={e => updateFilters({ leader: e.target.value })}>
                                <option value="">全部</option>
                                {myInspectorId && <option value="me">我負責的</option>}
                                {inspectors.map(i => <option key={i.id} value={String(i.id)}>{i.name}</option>)}
                            </Form.Select>
                        </Col>
                        <Col xs={6} md={2} className="pb-1 text-nowrap">
                            <Form.Check
                                type="switch"
                                id="capa-overdue-only"
                                label="只看逾期"
                                checked={overdueOnly}
                                onChange={e => updateFilters({ overdue: e.target.checked })}
                            />
                        </Col>
                        <Col xs={6} md={2}>
                            <Button variant="outline-secondary" size="sm" className="w-100" onClick={handleReset}>
                                清除篩選
                            </Button>
                        </Col>
                    </Row>
                </Card.Body>
            </Card>

            {/* CAPA 表格 */}
            <QueryErrorAlert show={isError} onRetry={refetch} />

            <Card className="shadow-sm">
                <Card.Body className="p-0">
                    <div className="table-responsive">
                        <Table hover className="dense-list-table mb-0">
                            <thead className="table-light">
                                <tr>
                                    <th>8D 單號</th>
                                    <th>來源</th>
                                    <th>廠商／客戶</th>
                                    <th>不良描述</th>
                                    <th>嚴格度</th>
                                    <th>嚴重度</th>
                                    <th>負責人</th>
                                    <th>目標結案日</th>
                                    <th>進度</th>
                                    <th>狀態</th>
                                    <th style={{ width: '120px' }}>操作</th>
                                </tr>
                            </thead>
                            <tbody>
                                {isLoading ? (
                                    <tr><td colSpan={11} className="text-center py-4 text-muted">載入中…</td></tr>
                                ) : capas.length === 0 ? (
                                    <tr>
                                        <td colSpan={11} className="text-center py-4 text-muted">
                                            <i className="bi bi-inbox fs-3 d-block mb-2" />
                                            查無 CAPA 資料
                                        </td>
                                    </tr>
                                ) : capas.map(item => (
                                    <tr key={item.id}>
                                        <td className="fw-semibold small">{item.no}</td>
                                        <td className="small">
                                            <Badge bg="light" text="dark">
                                                {item.source_type === 'ncmr' ? 'NCMR' : '客訴'}
                                            </Badge>
                                        </td>
                                        <td className="small">{item.vendor ?? '—'}</td>
                                        <td className="small" style={{ maxWidth: '180px' }}>
                                            <span className="text-truncate d-block" title={item.ncmr_description ?? ''}>
                                                {item.ncmr_description ?? '—'}
                                            </span>
                                        </td>
                                        <td className="small">
                                            <Badge bg={item.rigor === '完整8D' ? 'primary' : 'info'}>
                                                {item.rigor}
                                            </Badge>
                                        </td>
                                        <td>
                                            {item.severity && (
                                                <Badge bg={CAPA_SEVERITY_VARIANT[item.severity] ?? 'secondary'}>
                                                    {item.severity}
                                                </Badge>
                                            )}
                                        </td>
                                        <td className="small">{item.owner ?? '—'}</td>
                                        <td className="small text-nowrap">
                                            <DeadlineCell deadline={item.deadline} days={item.days_to_deadline} />
                                        </td>
                                        <td style={{ minWidth: '100px' }}>
                                            <div className="d-flex align-items-center gap-2">
                                                <ProgressBar
                                                    now={item.progress_percent}
                                                    variant={
                                                        item.progress_percent >= 100 ? 'success' :
                                                        item.progress_percent >= 50  ? 'primary' : 'warning'
                                                    }
                                                    style={{ height: '6px', flex: 1 }}
                                                />
                                                <span className="small text-muted" style={{ whiteSpace: 'nowrap' }}>
                                                    {item.progress_percent}%
                                                </span>
                                            </div>
                                        </td>
                                        <td>
                                            <StatusCell item={item} />
                                        </td>
                                        <td>
                                            <PermissionAction permission="capa.view" reasonDisplay="tooltip"><Button
                                                variant="outline-primary"
                                                size="sm"
                                                className="me-1"
                                                onClick={() => handleEdit(item)}
                                            >
                                                處理
                                            </Button></PermissionAction>
                                            {item.status === '已結案' ? (
                                                // 已結案為品質紀錄不可刪；停用的按鈕不觸發滑鼠事件，說明掛在外層
                                                <span className="d-inline-block" title="已結案的 CAPA 不可刪除；如需修改請先重新開啟">
                                                    <Button variant="outline-danger" size="sm" disabled
                                                        style={{ pointerEvents: 'none' }}>
                                                        刪除
                                                    </Button>
                                                </span>
                                            ) : (
                                                <PermissionAction permission="capa.close" reasonDisplay="tooltip"><Button
                                                    variant="outline-danger"
                                                    size="sm"
                                                    onClick={() => handleDelete(item)}
                                                    disabled={deleteMutation.isPending}
                                                >
                                                    刪除
                                                </Button></PermissionAction>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    </div>

                    {totalPages > 1 && (
                        <div className="px-3 py-2 border-top">
                            <PaginationBar page={page} perPage={PAGE_SIZE} total={data?.total ?? 0} totalPages={totalPages} onPageChange={setPage} />
                        </div>
                    )}
                </Card.Body>
            </Card>

            <CAPAModal
                show={showModal}
                capaId={editId}
                onHide={() => { setShowModal(false); setEditId(null); }}
            />
            <DeleteCapaDialog
                show={showDelete}
                capaNo={deleteTarget?.no ?? ''}
                sourceType={deleteTarget?.source_type ?? ''}
                submitting={deleteMutation.isPending}
                onCancel={() => setShowDelete(false)}
                onConfirm={reason => deleteTarget && deleteMutation.mutate(
                    { id: deleteTarget.id, reason },
                    { onSuccess: () => setShowDelete(false) },
                )}
            />
        </Container>
    );
};

export default CAPAPage;
