import { useState } from 'react';
import { Button, Col, Form, Row, Spinner } from 'react-bootstrap';

import AttachmentList from '../common/AttachmentList';
import AttachmentUploader from '../common/AttachmentUploader';
import ContainmentTable from './ContainmentTable';
import { hasContainmentData, type ContainmentDraftRow } from './capaContainment';

export interface D3PaneProps {
    action: string;
    setAction: (v: string) => void;
    effectiveDate: string;
    setEffectiveDate: (v: string) => void;
    verification: string;
    setVerification: (v: string) => void;
    notRequired: boolean;
    setNotRequired: (v: boolean) => void;
    containment: ContainmentDraftRow[];
    setContainment: (rows: ContainmentDraftRow[]) => void;
    /** 簡化流程可勾選「不需暫時對策」 */
    simplified?: boolean;
    readonly?: boolean;
    capaId: number;
    onSave: () => void;
    saving: boolean;
}

const SaveBar = ({ onSave, saving, readonly }: { onSave: () => void; saving: boolean; readonly?: boolean }) => {
    if (readonly) return null;
    return (
        <div className="d-flex justify-content-end mt-3">
            <Button variant="primary" onClick={onSave} disabled={saving}>
                {saving ? (
                    <>
                        <Spinner size="sm" className="me-2" />儲存中
                    </>
                ) : '儲存此步驟'}
            </Button>
        </div>
    );
};

const D3Pane = ({
    action,
    setAction,
    effectiveDate,
    setEffectiveDate,
    verification,
    setVerification,
    notRequired,
    setNotRequired,
    containment,
    setContainment,
    simplified,
    readonly,
    capaId,
    onSave,
    saving,
}: D3PaneProps) => {
    // 簡化流程的圍堵數量為選填、預設收合；已有資料時自動展開
    const [showContainment, setShowContainment] = useState(() => hasContainmentData(containment));
    const containmentVisible = !simplified || showContainment;

    return (
        <div>
            {/* 已勾選者即使切回完整 8D 也要顯示，才能取消勾選 */}
            {(simplified || notRequired) && (
                <Form.Check
                    type="switch"
                    id="capa-d3-not-required"
                    label={<span className="fw-semibold">不需暫時對策</span>}
                    checked={notRequired}
                    onChange={e => setNotRequired(e.target.checked)}
                    disabled={readonly}
                    className="mb-3"
                />
            )}

            {notRequired ? (
                <Form.Group controlId="capa-d3-action" className="mb-3">
                    <Form.Label className="fw-semibold">說明（選填）</Form.Label>
                    <Form.Control
                        as="textarea"
                        rows={2}
                        value={action}
                        onChange={e => setAction(e.target.value)}
                        disabled={readonly}
                        placeholder="例如：單一批次已全數報廢，無在製品或庫存需隔離…"
                    />
                </Form.Group>
            ) : (
                <>
                    <Form.Group controlId="capa-d3-action" className="mb-3">
                        <Form.Label className="fw-semibold">暫時對策內容</Form.Label>
                        <Form.Control
                            as="textarea"
                            rows={4}
                            value={action}
                            onChange={e => setAction(e.target.value)}
                            disabled={readonly}
                            placeholder="例如：隔離廠內庫存與在製品、出貨前全檢、通知客戶端挑選…"
                        />
                    </Form.Group>
                    <div className="mb-3">
                        {simplified ? (
                            <Button
                                variant="link" size="sm" className="px-0 mb-1 fw-semibold"
                                onClick={() => setShowContainment(v => !v)}
                                aria-expanded={showContainment}
                            >
                                <i className={`bi bi-chevron-${showContainment ? 'up' : 'down'} me-1`} />
                                圍堵數量（選填）
                            </Button>
                        ) : (
                            <div className="fw-semibold mb-1">圍堵數量</div>
                        )}
                        {containmentVisible && (
                            <>
                                <div className="text-muted small mb-2">
                                    依地點填寫可疑、已檢與不良數量；沒有數量的地點不會儲存。
                                </div>
                                <ContainmentTable rows={containment} onChange={setContainment} readonly={readonly} />
                            </>
                        )}
                    </div>
                    <Row className="mb-3">
                        <Col md={4}>
                            <Form.Group controlId="capa-d3-effective-date">
                                <Form.Label className="fw-semibold">生效日期</Form.Label>
                                <Form.Control
                                    type="date"
                                    value={effectiveDate}
                                    onChange={e => setEffectiveDate(e.target.value)}
                                    disabled={readonly}
                                />
                            </Form.Group>
                        </Col>
                        <Col md={8}>
                            <Form.Group controlId="capa-d3-verification">
                                <Form.Label className="fw-semibold">有效性驗證</Form.Label>
                                <Form.Control
                                    as="textarea"
                                    rows={2}
                                    value={verification}
                                    onChange={e => setVerification(e.target.value)}
                                    disabled={readonly}
                                    placeholder="例如：全檢後不良已全數隔離，後續 3 批出貨檢驗無再發生…"
                                />
                            </Form.Group>
                        </Col>
                    </Row>
                </>
            )}

            <hr className="my-3" />
            <h6 className="mb-2 text-muted small">D3 相關附件</h6>
            <AttachmentList entityType="capa" entityId={capaId} dStep="D3" canDelete={!readonly} />
            {!readonly && <AttachmentUploader entityType="capa" entityId={capaId} dStep="D3" />}

            <SaveBar onSave={onSave} saving={saving} readonly={readonly} />
        </div>
    );
};

export default D3Pane;
