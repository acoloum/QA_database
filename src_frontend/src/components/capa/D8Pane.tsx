import { Alert, Button, Form, Spinner } from 'react-bootstrap';
import PermissionAction from '../PermissionAction';
import { EFFECTIVENESS_TEMPLATE, effectivenessFilled } from './capaEffectiveness';

export interface CloseGateData {
    can_close: boolean;
    d6_passed: boolean;
    blocking_tasks: unknown[];
    missing_steps?: string[];
}

export interface D8PaneProps {
    confirmation: string;
    setConfirmation: (v: string) => void;
    closeGateData?: CloseGateData | null;
    closeGateLoading: boolean;
    isClosed: boolean;
    closeDate?: string | null;
    onClose: () => void;
    closing: boolean;
}

const D8Pane = ({
    confirmation,
    setConfirmation,
    closeGateData,
    closeGateLoading,
    isClosed,
    closeDate,
    onClose,
    closing,
}: D8PaneProps) => {
    const canClose = closeGateData?.can_close === true;
    const blockCount = closeGateData?.blocking_tasks?.length ?? 0;
    const missingSteps = closeGateData?.missing_steps ?? [];
    const filled = effectivenessFilled(confirmation);
    const templateOnly = !filled && confirmation.trim() !== '';

    if (isClosed) {
        return (
            <Alert variant="success" className="mt-2">
                <i className="bi bi-check-circle-fill me-2" />
                此 CAPA 已於 {closeDate ?? '-'} 結案。
            </Alert>
        );
    }

    return (
        <div>
            {closeGateLoading ? (
                <div className="text-center py-3">
                    <Spinner size="sm" animation="border" /> 檢查結案條件...
                </div>
            ) : (
                <>
                    {!closeGateData?.d6_passed && (
                        <Alert variant="warning" className="py-2 small">
                            <i className="bi bi-exclamation-triangle-fill me-2" />
                            D6 尚未勾選「驗證通過」，無法結案。
                        </Alert>
                    )}
                    {missingSteps.length > 0 && (
                        <Alert variant="warning" className="py-2 small">
                            <i className="bi bi-exclamation-triangle-fill me-2" />
                            以下步驟尚未完成，無法結案：{missingSteps.join('、')}
                        </Alert>
                    )}
                    {blockCount > 0 && (
                        <Alert variant="danger" className="py-2 small">
                            <i className="bi bi-x-circle-fill me-2" />
                            尚有 {blockCount} 個 D7 任務未完成或豁免，無法結案。
                        </Alert>
                    )}
                    {canClose && (
                        <Alert variant="success" className="py-2 small">
                            <i className="bi bi-check-circle-fill me-2" />
                            所有結案條件已滿足，可以結案。
                        </Alert>
                    )}
                </>
            )}

            <Form.Group controlId="capa-d8-confirmation" className="mb-3">
                <div className="d-flex justify-content-between align-items-end mb-1">
                    <Form.Label className="fw-semibold mb-0">效果確認 <span className="text-danger">*</span></Form.Label>
                    <Button
                        variant="link"
                        size="sm"
                        className="p-0"
                        disabled={confirmation.trim() !== ''}
                        title={confirmation.trim() ? '欄位已有內容，清空後才能帶入範本' : undefined}
                        onClick={() => setConfirmation(EFFECTIVENESS_TEMPLATE)}
                    >
                        <i className="bi bi-card-text me-1" />帶入範本
                    </Button>
                </div>
                <Form.Control
                    as="textarea"
                    rows={4}
                    value={confirmation}
                    onChange={e => setConfirmation(e.target.value)}
                    placeholder={'例：\n追蹤期間／批數：12/1～12/15 共 5 批\n追蹤結果：外徑全數合格，無同類不良\n是否再發生：否'}
                />
                <Form.Text className={templateOnly ? 'text-danger' : 'text-muted'} data-testid="d8-effectiveness-hint">
                    {templateOnly
                        ? '範本內容尚未填寫，請在冒號後補上追蹤期間、結果與是否再發生。'
                        : '結案前確認對策實際有效：追蹤了多久或幾批、結果如何、問題是否再發生。'}
                </Form.Text>
            </Form.Group>

            <div className="d-flex justify-content-end">
                <PermissionAction permission="capa.close"><Button
                    variant={canClose ? 'danger' : 'secondary'}
                    disabled={!canClose || !filled || closing}
                    onClick={onClose}
                >
                    {closing ? (
                        <>
                            <Spinner size="sm" animation="border" className="me-1" />結案中...
                        </>
                    ) : (
                        <>
                            <i className="bi bi-lock-fill me-1" />確認結案（不可逆）
                        </>
                    )}
                </Button></PermissionAction>
            </div>
        </div>
    );
};

export default D8Pane;
