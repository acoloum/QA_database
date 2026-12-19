import { useState } from 'react';
import { Button, Col, Form, Row, Spinner } from 'react-bootstrap';

import AttachmentList from '../common/AttachmentList';
import AttachmentUploader from '../common/AttachmentUploader';

export interface D2PaneProps {
    what: string;
    setWhat: (v: string) => void;
    where: string;
    setWhere: (v: string) => void;
    when: string;
    setWhen: (v: string) => void;
    who: string;
    setWho: (v: string) => void;
    why: string;
    setWhy: (v: string) => void;
    how: string;
    setHow: (v: string) => void;
    howMany: string;
    setHowMany: (v: string) => void;
    /** D0 症狀描述：完整 8D 作為 What 的參考，可一鍵帶入 */
    symptom?: string;
    /** 簡化流程只顯示問題描述與數量，其餘 5W2H 收合 */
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

const D2Pane = ({
    what,
    setWhat,
    where,
    setWhere,
    when,
    setWhen,
    who,
    setWho,
    why,
    setWhy,
    how,
    setHow,
    howMany,
    setHowMany,
    symptom = '',
    simplified,
    readonly,
    capaId,
    onSave,
    saving,
}: D2PaneProps) => {
    const hasSymptom = symptom.trim() !== '';
    const fields = [
        {
            id: 'capa-d2-what', label: 'What（是什麼）', value: what, set: setWhat,
            placeholder: !simplified && hasSymptom
                ? '留空即沿用 D0 症狀；可補充產品、規格、實測值、批號等具體描述'
                : undefined,
        },
        { id: 'capa-d2-where', label: 'Where（在哪裡）', value: where, set: setWhere },
        { id: 'capa-d2-when', label: 'When（何時）', value: when, set: setWhen },
        { id: 'capa-d2-who', label: 'Who（誰）', value: who, set: setWho },
        {
            id: 'capa-d2-why', label: 'Why（為何是問題）', value: why, set: setWhy,
            placeholder: '違反哪項規格或客戶要求（原因分析請填 D4）',
        },
        { id: 'capa-d2-how', label: 'How（如何發現）', value: how, set: setHow },
        { id: 'capa-d2-how-many', label: 'How Many（數量）', value: howMany, set: setHowMany },
    ];
    // What 尚未填寫時可帶入 D0 症狀再修改
    const canUseSymptom = !readonly && hasSymptom && what.trim() === '';
    const [showExtra, setShowExtra] = useState(false);

    // 簡化流程：What 改稱「問題描述」、How Many 改稱「數量」，其餘欄位收合
    const isMain = (id: string) => id === 'capa-d2-what' || id === 'capa-d2-how-many';
    const mainFields = simplified
        ? fields.filter(f => isMain(f.id)).map(f => ({
            ...f, label: f.id === 'capa-d2-what' ? '問題描述' : '數量',
        }))
        : fields;
    const extraFields = simplified ? fields.filter(f => !isMain(f.id)) : [];
    const filledExtra = extraFields.filter(f => f.value.trim()).length;
    const visibleFields = showExtra ? [...mainFields, ...extraFields] : mainFields;

    return (
        <div>
            {!simplified && hasSymptom && (
                <div className="border rounded bg-light px-3 py-2 mb-3 small">
                    <span className="text-muted me-2">D0 症狀描述</span>
                    <span style={{ whiteSpace: 'pre-wrap' }}>{symptom}</span>
                </div>
            )}
            <Row className="g-3 mb-3">
                {visibleFields.map(f => (
                    <Col md={6} key={f.label}>
                        <Form.Group controlId={f.id}>
                            <Form.Label className="fw-semibold small">{f.label}</Form.Label>
                            {f.id === 'capa-d2-what' && canUseSymptom && (
                                <Button
                                    variant="link" size="sm" className="py-0 ms-2 align-baseline"
                                    onClick={() => setWhat(symptom)}
                                >
                                    帶入 D0 症狀
                                </Button>
                            )}
                            <Form.Control
                                as="textarea"
                                rows={2}
                                value={f.value}
                                onChange={e => f.set(e.target.value)}
                                disabled={readonly}
                                placeholder={f.placeholder ?? f.label}
                            />
                        </Form.Group>
                    </Col>
                ))}
            </Row>
            {simplified && (
                <Button
                    variant="link"
                    size="sm"
                    className="px-0 mb-2"
                    onClick={() => setShowExtra(v => !v)}
                    aria-expanded={showExtra}
                >
                    <i className={`bi bi-chevron-${showExtra ? 'up' : 'down'} me-1`} />
                    {showExtra ? '收合其他 5W2H 欄位' : `顯示其他 5W2H 欄位（已填 ${filledExtra} 項）`}
                </Button>
            )}

            <hr className="my-3" />
            <h6 className="mb-2 text-muted small">D2 相關附件</h6>
            <AttachmentList entityType="capa" entityId={capaId} dStep="D2" canDelete={!readonly} />
            {!readonly && <AttachmentUploader entityType="capa" entityId={capaId} dStep="D2" />}

            <SaveBar onSave={onSave} saving={saving} readonly={readonly} />
        </div>
    );
};

export default D2Pane;
