import { Badge, Button, Card, Col, Form, Row, Spinner } from 'react-bootstrap';

import type { CAPASeverity } from '../../types';
import { groupInspectors, inspectorLabel, type InspectorItem } from './capaInspectors';
import { RIGOR_OPTIONS, SEVERITY_OPTIONS } from './capaOptions';
import { TARGET_DEADLINE_HINT } from './capaDeadline';

export interface SimplifiedBasicsBarProps {
    severity: CAPASeverity | '';
    setSeverity: (v: CAPASeverity | '') => void;
    rigor: string;
    setRigor: (v: string) => void;
    leader: number | '';
    setLeader: (v: number | '') => void;
    deadline: string;
    setDeadline: (v: string) => void;
    inspectors: InspectorItem[];
    readonly?: boolean;
    onSave: () => void;
    saving: boolean;
    /** 有尚未儲存的變更 */
    dirty?: boolean;
}

/**
 * 簡化 5D 的基本資訊列。
 * 簡化流程不顯示 D0／D1 分頁，嚴重度、嚴格度、負責人與期限改在這裡填寫，
 * 也讓使用者能把單據切回完整 8D。
 */
const SimplifiedBasicsBar = ({
    severity,
    setSeverity,
    rigor,
    setRigor,
    leader,
    setLeader,
    deadline,
    setDeadline,
    inspectors,
    readonly,
    onSave,
    saving,
    dirty,
}: SimplifiedBasicsBarProps) => {
    const grouped = groupInspectors(inspectors);

    return (
        <Card className="mb-3 border-info-subtle">
            <Card.Body className="py-2">
                <div className="small fw-semibold text-info-emphasis mb-2">
                    <i className="bi bi-info-circle me-1" />
                    基本資訊（簡化流程）
                    {dirty && !readonly && <Badge bg="warning" text="dark" className="ms-2">未儲存</Badge>}
                </div>
                <Row className="g-2 align-items-end">
                    <Col md={3}>
                        <Form.Group controlId="capa-basic-severity">
                            <Form.Label className="small fw-semibold mb-1">嚴重度</Form.Label>
                            <Form.Select
                                size="sm"
                                value={severity}
                                onChange={e => setSeverity(e.target.value as CAPASeverity | '')}
                                disabled={readonly}
                            >
                                <option value="">請選擇</option>
                                {SEVERITY_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                            </Form.Select>
                        </Form.Group>
                    </Col>
                    <Col md={3}>
                        <Form.Group controlId="capa-basic-rigor">
                            <Form.Label className="small fw-semibold mb-1">嚴格度</Form.Label>
                            <Form.Select
                                size="sm"
                                value={rigor}
                                onChange={e => setRigor(e.target.value)}
                                disabled={readonly}
                            >
                                {RIGOR_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                            </Form.Select>
                        </Form.Group>
                    </Col>
                    <Col md={3}>
                        <Form.Group controlId="capa-basic-leader">
                            <Form.Label className="small fw-semibold mb-1">
                                負責人 <span className="text-danger">*</span>
                            </Form.Label>
                            <Form.Select
                                size="sm"
                                value={leader}
                                onChange={e => setLeader(e.target.value ? Number(e.target.value) : '')}
                                disabled={readonly}
                            >
                                <option value="">請選擇</option>
                                {Object.entries(grouped).map(([grp, items]) => (
                                    <optgroup key={grp} label={grp}>
                                        {items.map(i => <option key={i.id} value={i.id}>{inspectorLabel(i)}</option>)}
                                    </optgroup>
                                ))}
                            </Form.Select>
                        </Form.Group>
                    </Col>
                    <Col md={2}>
                        <Form.Group controlId="capa-basic-deadline">
                            <Form.Label className="small fw-semibold mb-1">目標結案日</Form.Label>
                            <Form.Control
                                size="sm"
                                type="date"
                                title={TARGET_DEADLINE_HINT}
                                value={deadline}
                                onChange={e => setDeadline(e.target.value)}
                                disabled={readonly}
                            />
                        </Form.Group>
                    </Col>
                    {!readonly && (
                        <Col md={1} className="d-grid">
                            <Button variant="outline-primary" size="sm" onClick={onSave} disabled={saving}>
                                {saving ? <Spinner size="sm" animation="border" /> : '儲存'}
                            </Button>
                        </Col>
                    )}
                </Row>
            </Card.Body>
        </Card>
    );
};

export default SimplifiedBasicsBar;
