import { Alert, Button, Col, Form, Row, Spinner } from 'react-bootstrap';

import AttachmentList from '../common/AttachmentList';
import AttachmentUploader from '../common/AttachmentUploader';
import type { CAPAIcaStatus } from '../../types';

export interface D6PaneProps {
    implDate: string;
    setImplDate: (v: string) => void;
    result: string;
    setResult: (v: string) => void;
    verified: boolean;
    setVerified: (v: boolean) => void;
    /** D3 的暫時對策內容；有內容時須記錄其處置 */
    interimAction: string;
    icaStatus: CAPAIcaStatus | '';
    setIcaStatus: (v: CAPAIcaStatus | '') => void;
    icaRemovedDate: string;
    setIcaRemovedDate: (v: string) => void;
    icaKeepReason: string;
    setIcaKeepReason: (v: string) => void;
    /** 完整 8D：結案前必須完成處置 */
    icaRequired?: boolean;
    /** 完整 8D：勾選驗證通過前須填實施日期 */
    implDateRequired?: boolean;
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

const D6Pane = ({
    implDate,
    setImplDate,
    result,
    setResult,
    verified,
    setVerified,
    interimAction,
    icaStatus,
    setIcaStatus,
    icaRemovedDate,
    setIcaRemovedDate,
    icaKeepReason,
    setIcaKeepReason,
    icaRequired,
    implDateRequired,
    readonly,
    capaId,
    onSave,
    saving,
}: D6PaneProps) => {
    // 勾選「驗證通過」前必填的欄位（與後端 _d6_verification_missing 一致）
    const missing = [
        ...(result.trim() ? [] : ['驗證結果']),
        ...(implDateRequired && !implDate ? ['實施日期'] : []),
    ];
    const required = <span className="text-danger">*</span>;

    return (
        <div>
            <Row className="mb-3">
                <Col md={4}>
                    <Form.Group controlId="capa-d6-implement-date">
                        <Form.Label className="fw-semibold">實施日期 {implDateRequired && required}</Form.Label>
                        <Form.Control
                            type="date"
                            value={implDate}
                            onChange={e => setImplDate(e.target.value)}
                            disabled={readonly}
                        />
                    </Form.Group>
                </Col>
            </Row>
            <Form.Group controlId="capa-d6-result" className="mb-3">
                <Form.Label className="fw-semibold">驗證結果 {required}</Form.Label>
                <Form.Control
                    as="textarea"
                    rows={4}
                    value={result}
                    onChange={e => setResult(e.target.value)}
                    disabled={readonly}
                    placeholder="例：實施後連續追蹤 3 批，各抽 30 支量測外徑皆在公差內，無不良再發"
                />
            </Form.Group>
            {interimAction.trim() !== '' && (
                <fieldset className="border rounded px-3 py-2 mb-3">
                    <legend className="float-none w-auto px-1 fs-6 fw-semibold mb-1">
                        暫時對策處置
                        {icaRequired && <span className="text-muted small fw-normal ms-2">（完整 8D 結案前須完成）</span>}
                    </legend>
                    <div className="small text-muted mb-2" style={{ whiteSpace: 'pre-wrap' }}>
                        D3 暫時對策：{interimAction}
                    </div>
                    <div className="mb-2">
                        {(['已解除', '持續保留'] as const).map(option => (
                            <Form.Check
                                key={option}
                                inline
                                type="radio"
                                name="capa-d6-ica-status"
                                id={`capa-d6-ica-${option}`}
                                label={option}
                                checked={icaStatus === option}
                                onChange={() => setIcaStatus(option)}
                                disabled={readonly}
                            />
                        ))}
                    </div>
                    {icaStatus === '已解除' && (
                        <Form.Group controlId="capa-d6-ica-removed-date" style={{ maxWidth: 240 }}>
                            <Form.Label className="small fw-semibold">解除日期</Form.Label>
                            <Form.Control
                                type="date" size="sm" value={icaRemovedDate}
                                onChange={e => setIcaRemovedDate(e.target.value)} disabled={readonly}
                            />
                        </Form.Group>
                    )}
                    {icaStatus === '持續保留' && (
                        <Form.Group controlId="capa-d6-ica-keep-reason">
                            <Form.Label className="small fw-semibold">保留原因</Form.Label>
                            <Form.Control
                                as="textarea" rows={2} size="sm" value={icaKeepReason}
                                onChange={e => setIcaKeepReason(e.target.value)} disabled={readonly}
                                placeholder="例如：客戶要求持續全檢三個月…"
                            />
                        </Form.Group>
                    )}
                </fieldset>
            )}
            <Form.Check
                type="switch"
                id="d6-verified"
                label={<span className="fw-semibold text-success">✓ 確認驗證通過（開放 D8 結案）</span>}
                checked={verified}
                onChange={e => setVerified(e.target.checked)}
                // 已勾選者仍可取消；未勾選者須先補齊必填欄位
                disabled={readonly || (!verified && missing.length > 0)}
                className={missing.length > 0 && !readonly ? 'mb-1' : 'mb-3'}
            />
            {missing.length > 0 && !readonly && (
                <div className={`small mb-3 ${verified ? 'text-danger' : 'text-muted'}`} data-testid="d6-verify-missing">
                    {verified ? '已勾選驗證通過，請補填' : '勾選前請先填寫'}：{missing.join('、')}
                </div>
            )}
            {verified && missing.length === 0 && (
                <Alert variant="success" className="py-2 small">
                    <i className="bi bi-check-circle-fill me-2" />
                    D6 驗證已通過，可進行 D8 結案。
                </Alert>
            )}

            <hr className="my-3" />
            <h6 className="mb-2 text-muted small">D6 相關附件</h6>
            <AttachmentList entityType="capa" entityId={capaId} dStep="D6" canDelete={!readonly} />
            {!readonly && <AttachmentUploader entityType="capa" entityId={capaId} dStep="D6" />}

            <SaveBar onSave={onSave} saving={saving} readonly={readonly} />
        </div>
    );
};

export default D6Pane;
