import { useState, useEffect } from 'react';
import { Button, Card, Table, Badge, Col, Form } from 'react-bootstrap';
import RowActionMenu from '../../components/common/RowActionMenu';
import type { NCMR } from '../../types';
import NCMRModal from '../../components/ncmr/NCMRModal';
import DispositionModal from '../../components/ncmr/DispositionModal';
import ConfirmActionModal, { type ConfirmActionState } from '../../components/common/ConfirmActionModal';
import FilterBar from '../../components/common/FilterBar';
import PaginationBar from '../../components/common/PaginationBar';
import { useNavigate } from 'react-router';
import { useNCMRList, useDeleteNCMR, useCreateCAPA, useNCMRDetail } from '../../hooks/useNCMR';
import type { NCMRListParams } from '../../hooks/useNCMR';
import { buildNcmrPrintHtml, buildReworkFromNcmrUrl } from './ncmrPageUtils';
import PermissionAction from '../../components/PermissionAction';
import { useAuth } from '../../context/useAuth';
import QueryErrorAlert from '../../components/common/QueryErrorAlert';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { useListExport } from '../../hooks/useListExport';
import ExportExcelButton from '../../components/common/ExportExcelButton';

const EMPTY_FILTERS: NCMRListParams = {
    page: 1, per_page: 20,
    date_from: '', date_to: '', source: '', vendor: '', material: '', product_info: '', status: ''
};

const NCMRPage = () => {
    const { hasPermission } = useAuth();
    const canEdit = hasPermission('ncmr.edit') || hasPermission('ncmr.edit_own');
    const navigate = useNavigate();
    const [filters, setFilters] = useState<NCMRListParams>(EMPTY_FILTERS);
    const [page, setPage] = useState(1);

    // 模糊搜尋欄位防抖：輸入框即時顯示，停止輸入後才送進查詢鍵，避免每個按鍵都打一次 API
    const debouncedVendor = useDebouncedValue(filters.vendor ?? '');
    const debouncedMaterial = useDebouncedValue(filters.material ?? '');
    const debouncedProductInfo = useDebouncedValue(filters.product_info ?? '');

    const queryFilters: NCMRListParams = {
        ...filters,
        vendor: debouncedVendor,
        material: debouncedMaterial,
        product_info: debouncedProductInfo,
    };

    const activeParams: NCMRListParams = {
        ...Object.fromEntries(Object.entries(queryFilters).filter(([, v]) => v !== '')),
        page,
        per_page: 20,
    };

    const { data: result, isLoading, isError, refetch } = useNCMRList(activeParams);
    const ncmrList = result?.data ?? [];
    const total = result?.total ?? 0;

    const deleteMutation = useDeleteNCMR();
    const createCAPAMutation = useCreateCAPA();

    // 匯出沿用列表的篩選條件（已防抖），但不帶分頁參數
    const exportMutation = useListExport<NCMRListParams>('/ncmr/export', '不合格品清單');
    const exportFilters: NCMRListParams = { ...queryFilters, page: undefined, per_page: undefined };

    const [showModal, setShowModal] = useState(false);
    const [showDisposeModal, setShowDisposeModal] = useState(false);
    const [editId, setEditId] = useState<number | null>(null);
    const [disposeItem, setDisposeItem] = useState<NCMR | null>(null);
    const [printItem, setPrintItem] = useState<NCMR | null>(null);
    const [confirmAction, setConfirmAction] = useState<ConfirmActionState | null>(null);

    const { data: printDetail } = useNCMRDetail(printItem?.id || null);

    const handleFilterChange = (key: string, value: string) => {
        setFilters(prev => ({ ...prev, [key]: value }));
        setPage(1);
    };

    const handleReset = () => {
        setFilters(EMPTY_FILTERS);
        setPage(1);
    };

    useEffect(() => {
        if (printItem && printDetail) {
            const pw = window.open('', '_blank', 'width=800,height=600');
            if (pw) { pw.document.write(buildNcmrPrintHtml(printDetail)); pw.document.close(); }
            queueMicrotask(() => setPrintItem(null));
        }
    }, [printItem, printDetail]);

    const handleDelete = async (id: number) => {
        setConfirmAction({
            title: '刪除異常單',
            message: `確定要刪除異常單 #${id} 嗎？此動作無法復原。`,
            confirmLabel: '刪除',
            confirmVariant: 'danger',
            onConfirm: async () => {
              await deleteMutation.mutateAsync(id);
            },
        });
    };

    const convertToRework = (id: number, no: string) => {
        setConfirmAction({
            title: '開立重工申請',
            message: '確定要針對此異常單開立重工申請嗎？',
            confirmLabel: '開立',
            confirmVariant: 'primary',
            onConfirm: () => {
              window.open(buildReworkFromNcmrUrl(id, no), '_blank');
            },
        });
    };

    const convertTo8D = async (id: number) => {
        setConfirmAction({
            title: '開立 8D 矯正措施',
            message: '確定要針對此異常單開立 8D 矯正措施嗎？',
            confirmLabel: '開立',
            confirmVariant: 'primary',
            onConfirm: async () => {
                const res = await createCAPAMutation.mutateAsync(id);
                if (res.id) navigate(`/capa?editId=${res.id}`);
            },
        });
    };

    const renderStatusBadge = (status: string) => {
        let bg = 'secondary';
        if (status === '已結案') bg = 'success';
        else if (status === '轉CAPA') bg = 'primary';
        else if (status === '待處理') bg = 'warning';
        return <Badge bg={bg} text={bg === 'warning' ? 'dark' : 'white'}>{status}</Badge>;
    };

    const renderProgress = (item: NCMR) => {
        const badges = [];
        if (item.car_status) badges.push(<Badge key="car" bg={item.car_status === '已結案' ? 'success' : 'info'} className="d-block mb-1">CAR: {item.car_status}</Badge>);
        if (item.capa_status) badges.push(<Badge key="capa" bg={item.capa_status === '已結案' ? 'success' : 'warning'} text="dark" className="d-block mb-1">8D: {item.capa_status}</Badge>);
        if (item.rework_count && item.rework_count > 0) {
            badges.push(<Badge key="rework" bg={item.rework_status === '已完成' ? 'success' : 'primary'} className="d-block mb-1">重工: {item.rework_status === '已完成' ? '已完成' : `執行 ${item.rework_count} 次`}</Badge>);
        }
        return badges.length > 0 ? badges : '-';
    };

    return (
        <div className="p-0">
            <div className="d-flex justify-content-between align-items-center mb-4">
                <h2 className="text-danger fw-bold"><i className="bi bi-exclamation-octagon"></i> 不合格品管理 (NCMR)</h2>
                <div>
                    <Button className="btn-back-home me-2" onClick={() => navigate('/')}>
                        <i className="bi bi-arrow-left"></i> 回首頁
                    </Button>
                    <ExportExcelButton
                        className="me-2"
                        onClick={() => exportMutation.mutate(exportFilters)}
                        isExporting={exportMutation.isPending}
                        disabled={total === 0}
                    />
                    <PermissionAction permission="ncmr.create"><Button variant="primary" onClick={() => { setEditId(null); setShowModal(true); }}>
                        <i className="bi bi-plus-lg"></i> 新增異常單
                    </Button></PermissionAction>
                </div>
            </div>

            <FilterBar onReset={handleReset}>
                <Col md={2}><Form.Label className="small mb-1">日期（起）</Form.Label><Form.Control size="sm" type="date" value={filters.date_from ?? ''} onChange={e => handleFilterChange('date_from', e.target.value)} /></Col>
                <Col md={2}><Form.Label className="small mb-1">日期（迄）</Form.Label><Form.Control size="sm" type="date" value={filters.date_to ?? ''} onChange={e => handleFilterChange('date_to', e.target.value)} /></Col>
                <Col md={1}><Form.Label className="small mb-1">來源</Form.Label>
                    <Form.Select size="sm" value={filters.source ?? ''} onChange={e => handleFilterChange('source', e.target.value)}>
                        <option value="">全部</option>
                        <option value="進料">進料</option>
                        <option value="巡檢">巡檢</option>
                        <option value="出貨檢">出貨檢</option>
                        <option value="客訴">客訴</option>
                        <option value="退貨">退貨</option>
                    </Form.Select>
                </Col>
                <Col md={2}><Form.Label className="small mb-1">廠商</Form.Label><Form.Control size="sm" placeholder="模糊搜尋" value={filters.vendor ?? ''} onChange={e => handleFilterChange('vendor', e.target.value)} /></Col>
                <Col md={1}><Form.Label className="small mb-1">材質</Form.Label><Form.Control size="sm" placeholder="模糊搜尋" value={filters.material ?? ''} onChange={e => handleFilterChange('material', e.target.value)} /></Col>
                <Col md={2}><Form.Label className="small mb-1">規格</Form.Label><Form.Control size="sm" placeholder="模糊搜尋" value={filters.product_info ?? ''} onChange={e => handleFilterChange('product_info', e.target.value)} /></Col>
                <Col md={1}><Form.Label className="small mb-1">狀態</Form.Label>
                    <Form.Select size="sm" value={filters.status ?? ''} onChange={e => handleFilterChange('status', e.target.value)}>
                        <option value="">全部</option>
                        <option value="待處理">待處理</option>
                        <option value="CAR處理中">CAR處理中</option>
                        <option value="CAR已完成">CAR已完成</option>
                    </Form.Select>
                </Col>
            </FilterBar>

            <QueryErrorAlert show={isError} onRetry={refetch} />

            <Card className="shadow-sm ncmr-list-card">
                <Card.Body className="p-0">
                    <Table responsive hover className="align-middle table-compact dense-list-table mb-0">
                        <thead className="table-light">
                            <tr>
                                <th>單號</th><th>日期</th><th>來源</th><th>廠商</th><th>材質</th>
                                <th>規格</th><th>不合格數量</th><th>不良描述</th><th>不良原因</th>
                                <th>判定結果</th><th>狀態</th><th>處理進度</th><th className="action-column-dropdown">操作</th>
                            </tr>
                        </thead>
                        <tbody>
                            {isLoading ? (
                                <tr><td colSpan={13} className="text-center py-4">載入中...</td></tr>
                            ) : ncmrList.length === 0 ? (
                                <tr><td colSpan={13} className="text-center py-4">無資料</td></tr>
                            ) : (
                                ncmrList.map((item: NCMR) => (
                                    <tr key={item.id}>
                                        <td>{item.no || item.id}</td>
                                        <td>{item.date}</td>
                                        <td><Badge bg="secondary">{item.source}</Badge></td>
                                        <td>{item.vendor || '-'}</td>
                                        <td>{item.material || '-'}</td>
                                        <td>{item.product_info || '-'}</td>
                                        <td>{item.defect_qty ?? '-'}</td>
                                        <td>
                                            <div className="text-truncate" style={{ maxWidth: '220px' }} title={item.defect_desc || ''}>
                                                {item.defect_desc || '-'}
                                            </div>
                                        </td>
                                        <td>{item.defect_reason ? <Badge bg="info">{item.defect_reason.split(':')[0]}</Badge> : item.defect_category ? <Badge bg="secondary">{item.defect_category}</Badge> : '-'}</td>
                                        <td><PermissionAction permission="ncmr.view" reasonDisplay="tooltip"><button type="button" className="btn btn-link ncmr-result-link" onClick={() => { setDisposeItem(item); setShowDisposeModal(true); }}>{item.result || '-'}</button></PermissionAction></td>
                                        <td>{renderStatusBadge(item.status)}</td>
                                        <td>{renderProgress(item)}</td>
                                        <td>
                                            <RowActionMenu items={[
                                                { label: '列印', onClick: () => setPrintItem(item) },
                                                { label: '編輯', onClick: () => { setEditId(item.id); setShowModal(true); }, disabled: !canEdit, disabledReason: hasPermission('ncmr.edit_own') ? '只能編輯本人建立的 NCMR' : '需要 ncmr.edit 權限' },
                                                { label: '轉重工', onClick: () => convertToRework(item.id, item.no || String(item.id)), disabled: !hasPermission('rework.create'), disabledReason: '需要 rework.create 權限' },
                                                { label: '轉8D', onClick: () => convertTo8D(item.id), disabled: !(hasPermission('ncmr.edit') && hasPermission('capa.create')), disabledReason: '需要 ncmr.edit 與 capa.create 權限' },
                                                { label: '刪除', onClick: () => handleDelete(item.id), danger: true, disabled: !hasPermission('ncmr.delete'), disabledReason: '需要 ncmr.delete 權限' },
                                            ]} />
                                        </td>
                                    </tr>
                                ))
                            )}
                        </tbody>
                    </Table>
                </Card.Body>
            </Card>

            <PaginationBar page={page} perPage={20} total={total} onPageChange={setPage} />

            <NCMRModal show={showModal} handleClose={() => { setShowModal(false); setEditId(null); }} onSuccess={() => {}} editId={editId} />
            <DispositionModal show={showDisposeModal} handleClose={() => setShowDisposeModal(false)} onSuccess={() => {}} item={disposeItem} />
            <ConfirmActionModal action={confirmAction} onHide={() => setConfirmAction(null)} />
        </div>
    );
};

export default NCMRPage;
