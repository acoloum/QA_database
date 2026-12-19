import { useState } from 'react';
import {
    Modal, Button, Nav, Tab, Alert,
    Badge, ProgressBar, Spinner,
} from 'react-bootstrap';
import {
    useCapaDetail,
    useUpdateCapaStep,
    useCapaCloseGate,
    useCloseCapa,
    useReopenCapa,
    useRecordCapaFollowUp,
    CAPA_SEVERITY_VARIANT,
    D_STEP_LABELS,
} from '../../hooks/useCapa';
import { useInspectors } from '../../hooks/useInspectors';
import D0Pane from './D0Pane';
import D1Pane from './D1Pane';
import D2Pane from './D2Pane';
import D3Pane from './D3Pane';
import D4Pane from './D4Pane';
import D5Pane from './D5Pane';
import D6Pane from './D6Pane';
import D7Pane from './D7Pane';
import D8Pane from './D8Pane';
import SourceInfoBanner from './SourceInfoBanner';
import SimplifiedBasicsBar from './SimplifiedBasicsBar';
import ReopenCapaDialog from './ReopenCapaDialog';
import CloseCapaDialog from './CloseCapaDialog';
import CapaFollowUpPanel from './CapaFollowUpPanel';
import ReopenHistory from './ReopenHistory';
import SimilarCapaPanel from './SimilarCapaPanel';
import CapaHistoryDialog from './CapaHistoryDialog';
import CapaConflictAlert from './CapaConflictAlert';
import ReportExportButtons from './ReportExportButtons';
import PermissionAction from '../PermissionAction';
import { useCapaDraft, type DraftSection } from './useCapaDraft';
import { useAuth } from '../../context/useAuth';

// ── 介面 Props ────────────────────────────────────────────────
interface CAPAModalProps {
    show: boolean;
    capaId: number | null;
    onHide: () => void;
}

// ══════════════════════════════════════════════════════════════
// 主元件：CAPAModal
// ══════════════════════════════════════════════════════════════
const CAPAModal = ({ show, capaId, onHide }: CAPAModalProps) => {
    const { hasPermission } = useAuth();
    const { data: capa, isLoading } = useCapaDetail(capaId);
    const { data: inspectors = [] }  = useInspectors({ enabled: show });
    const updateStep  = useUpdateCapaStep();
    const closeGate   = useCapaCloseGate(capaId);
    const closeMut    = useCloseCapa();
    const reopenMut   = useReopenCapa();
    const followUpMut = useRecordCapaFollowUp();
    const [showReopen, setShowReopen] = useState(false);
    const [showHistory, setShowHistory] = useState(false);
    const [showCloseConfirm, setShowCloseConfirm] = useState(false);

    // 唯讀模式（已結案）
    const isClosed = capa?.status === '已結案';
    const isReadOnly = isClosed || !hasPermission('capa.edit');

    const draft = useCapaDraft({
        capa,
        capaId,
        isClosed,
        onUpdateStep: (id, data) => updateStep.mutateAsync({ id, data }),
        onCloseCapa: data => closeMut.mutate(data, { onSuccess: () => setShowCloseConfirm(false) }),
    });
    const {
        activeTab, setActiveTab, steps, stepDone, stepDirty, basicsDirty, hasUnsavedChanges, unsavedStepLabels, handleSeverityChange,
        d0Symptom, setD0Symptom, d0Emergency, setD0Emergency, d0Criteria, setD0Criteria, d0Severity, d0Rigor, setD0Rigor, d0Deadline, setD0Deadline,
        d1Champion, setD1Champion, d1Leader, setD1Leader, d1Members, setD1Members,
        d2What, setD2What, d2Where, setD2Where, d2When, setD2When, d2Who, setD2Who, d2Why, setD2Why, d2How, setD2How, d2HowMany, setD2HowMany,
        d3Action, setD3Action, d3EffDate, setD3EffDate, d3Verif, setD3Verif, d3NotRequired, setD3NotRequired, d3Containment, setD3Containment,
        d4Tool, setD4Tool, d4FiveWhy, setD4FiveWhy, d4Fishbone, setD4Fishbone, d4RootCause, setD4RootCause, d4EscapeCause, setD4EscapeCause,
        d5Action, setD5Action, d5EscapeAction, setD5EscapeAction, d5PlannedDate, setD5PlannedDate, d5VerifyPlan, setD5VerifyPlan,
        d6ImplDate, setD6ImplDate, d6Result, setD6Result, d6Verified, setD6Verified,
        d6IcaStatus, setD6IcaStatus, d6IcaRemovedDate, setD6IcaRemovedDate, d6IcaKeepReason, setD6IcaKeepReason,
        d7Actions, toggleD7, updateD7Field, d7NotRequired, setD7NotRequired,
        d8Confirm, setD8Confirm, handleClose8D,
        saveBasics, saveD0, saveD1, saveD2, saveD3, saveD4, saveD5, saveD6, saveD7,
        sectionConflict, dismissConflict, applyTheirs,
    } = draft;

    // 只讓正在儲存的分頁顯示轉圈；其他分頁照常可編輯、可儲存
    const savingStep = updateStep.isPending ? updateStep.variables?.data.step : undefined;
    const savingFor = (section: string) => savingStep === section;

    if (!show) return null;

    // 各分頁分開儲存，關閉前提醒尚未儲存的變更，避免悄悄遺失
    const handleHide = () => {
        if (!isReadOnly && hasUnsavedChanges
            && !window.confirm('有尚未儲存的變更（分頁標有「未儲存」），確定要關閉嗎？')) {
            return;
        }
        onHide();
    };

    // D0／D2 建立時從來源預填，需使用者確認並儲存後才算完成
    const prefillNotice = (n: number) => !isReadOnly && !stepDone(n) && (
        <Alert variant="info" className="py-2 small">
            <i className="bi bi-info-circle me-1" />
            內容已從來源預填，請確認或修改後按「儲存此步驟」，此步驟才算完成。
        </Alert>
    );

    // 儲存被拒（分頁已被他人修改）時，在該分頁上方列出兩人都改過的欄位
    const personName = (id: number) => inspectors.find(i => i.id === id)?.name ?? `人員 ${id}`;
    const conflictNotice = (section: DraftSection) => {
        const conflict = sectionConflict(section);
        return conflict && (
            <CapaConflictAlert
                conflict={conflict}
                personName={personName}
                readonly={isReadOnly}
                onApplyTheirs={applyTheirs}
                onShowHistory={() => setShowHistory(true)}
                onDismiss={() => dismissConflict(section)}
            />
        );
    };

    // 切換嚴格度後原分頁可能已不在步驟內（例如 D0），改顯示第一個有效步驟
    const currentTab = steps.some(n => `d${n}` === activeTab) ? activeTab : `d${steps[0]}`;
    // 簡化流程的面板只顯示必要欄位（依目前選擇的嚴格度，與分頁一致）
    const isSimplified = d0Rigor === '簡化5D';

    return (
        <Modal show={show} onHide={handleHide} size="xl" backdrop="static" scrollable>
            <Modal.Header closeButton>
                <Modal.Title>
                    <i className="bi bi-shield-check me-2 text-primary" />
                    CAPA {capa?.no ?? '—'}
                    {isClosed && <Badge bg="success" className="ms-2 fs-6">已結案</Badge>}
                </Modal.Title>
            </Modal.Header>

            <Modal.Body>
                {isLoading ? (
                    <div className="text-center py-5">
                        <Spinner animation="border" />
                        <div className="mt-2 text-muted small">載入中…</div>
                    </div>
                ) : !capa ? (
                    <Alert variant="warning">找不到 CAPA 資料</Alert>
                ) : (
                    <>
                        {/* 整體進度條 */}
                        <div className="mb-3">
                            <div className="d-flex justify-content-between align-items-center mb-1">
                                <span className="small fw-semibold">整體進度</span>
                                <span className="small text-muted">
                                    {capa.progress.completed_steps}/{capa.progress.total_steps} 步驟完成
                                </span>
                            </div>
                            <ProgressBar
                                now={capa.progress.percent}
                                variant={capa.progress.percent >= 100 ? 'success' : capa.progress.percent >= 50 ? 'primary' : 'warning'}
                                label={`${capa.progress.percent}%`}
                                style={{ height: '12px' }}
                            />
                        </div>

                        {/* 來源資訊 */}
                        <SourceInfoBanner capa={capa} />

                        <ReopenHistory history={capa.reopen_history ?? []} />

                        <SimilarCapaPanel
                            key={capa.id}
                            capaId={capa.id}
                            createdAt={capa.created_at}
                            defaultOpen={!isClosed}
                        />

                        {/* 簡化流程沒有 D0／D1 分頁：以已儲存的嚴格度判斷，切回 8D 前仍可在此儲存 */}
                        {capa.rigor === '簡化5D' && conflictNotice('basics')}
                        {capa.rigor === '簡化5D' && (
                            <SimplifiedBasicsBar
                                severity={d0Severity} setSeverity={handleSeverityChange}
                                rigor={d0Rigor} setRigor={setD0Rigor}
                                leader={d1Leader} setLeader={setD1Leader}
                                deadline={d0Deadline} setDeadline={setD0Deadline}
                                inspectors={inspectors}
                                readonly={isReadOnly}
                                onSave={saveBasics}
                                saving={savingFor('basics')}
                                dirty={basicsDirty}
                            />
                        )}

                        {/* 步驟 Tab 列 */}
                        <Tab.Container activeKey={currentTab} onSelect={k => k && setActiveTab(k)}>
                            <Nav variant="pills" className="mb-3 flex-wrap gap-1">
                                {steps.map(n => (
                                    <Nav.Item key={n}>
                                        <Nav.Link eventKey={`d${n}`} className="py-1 px-2 small">
                                            {stepDone(n)
                                                ? <i className="bi bi-check-circle-fill text-success me-1" />
                                                : <i className="bi bi-circle me-1 text-muted" />
                                            }
                                            {D_STEP_LABELS[n]}
                                            {stepDirty(n) && (
                                                <Badge bg="warning" text="dark" className="ms-1">未儲存</Badge>
                                            )}
                                        </Nav.Link>
                                    </Nav.Item>
                                ))}
                            </Nav>

                            <Tab.Content>
                                {/* ── D0 緊急應對 ──────────────────────────── */}
                                <Tab.Pane eventKey="d0">
                                    {conflictNotice('D0')}
                                    {prefillNotice(0)}
                                    <D0Pane
                                        symptom={d0Symptom} setSymptom={setD0Symptom}
                                        emergencyAction={d0Emergency} setEmergencyAction={setD0Emergency}
                                        criteria={d0Criteria} setCriteria={setD0Criteria}
                                        severity={d0Severity} setSeverity={handleSeverityChange}
                                        rigor={d0Rigor} setRigor={setD0Rigor}
                                        deadline={d0Deadline} setDeadline={setD0Deadline}
                                        readonly={isReadOnly}
                                        capaId={capa.id}
                                        onSave={saveD0}
                                        saving={savingFor('D0')}
                                    />
                                </Tab.Pane>

                                {/* ── D1 成立團隊 ──────────────────────────── */}
                                <Tab.Pane eventKey="d1">
                                    {conflictNotice('D1')}
                                    <D1Pane
                                        champion={d1Champion} setChampion={setD1Champion}
                                        leader={d1Leader} setLeader={setD1Leader}
                                        members={d1Members} setMembers={setD1Members}
                                        inspectors={inspectors}
                                        readonly={isReadOnly}
                                        onSave={saveD1}
                                        saving={savingFor('D1')}
                                    />
                                </Tab.Pane>

                                {/* ── D2 問題描述（5W2H）───────────────────── */}
                                <Tab.Pane eventKey="d2">
                                    {conflictNotice('D2')}
                                    {prefillNotice(2)}
                                    <D2Pane
                                        what={d2What} setWhat={setD2What}
                                        symptom={d0Symptom}
                                        where={d2Where} setWhere={setD2Where}
                                        when={d2When} setWhen={setD2When}
                                        who={d2Who} setWho={setD2Who}
                                        why={d2Why} setWhy={setD2Why}
                                        how={d2How} setHow={setD2How}
                                        howMany={d2HowMany} setHowMany={setD2HowMany}
                                        simplified={isSimplified}
                                        readonly={isReadOnly}
                                        capaId={capa.id}
                                        onSave={saveD2}
                                        saving={savingFor('D2')}
                                    />
                                </Tab.Pane>

                                {/* ── D3 暫時對策 ──────────────────────────── */}
                                <Tab.Pane eventKey="d3">
                                    {conflictNotice('D3')}
                                    <D3Pane
                                        action={d3Action} setAction={setD3Action}
                                        effectiveDate={d3EffDate} setEffectiveDate={setD3EffDate}
                                        verification={d3Verif} setVerification={setD3Verif}
                                        notRequired={d3NotRequired} setNotRequired={setD3NotRequired}
                                        containment={d3Containment} setContainment={setD3Containment}
                                        simplified={isSimplified}
                                        readonly={isReadOnly}
                                        capaId={capa.id}
                                        onSave={saveD3}
                                        saving={savingFor('D3')}
                                    />
                                </Tab.Pane>

                                {/* ── D4 根本原因 ──────────────────────────── */}
                                <Tab.Pane eventKey="d4">
                                    {conflictNotice('D4')}
                                    <D4Pane
                                        tool={d4Tool} setTool={setD4Tool}
                                        fiveWhy={d4FiveWhy} setFiveWhy={setD4FiveWhy}
                                        fishbone={d4Fishbone} setFishbone={setD4Fishbone}
                                        rootCause={d4RootCause} setRootCause={setD4RootCause}
                                        escapeCause={d4EscapeCause} setEscapeCause={setD4EscapeCause}
                                        simplified={isSimplified}
                                        readonly={isReadOnly}
                                        onSave={saveD4}
                                        saving={savingFor('D4')}
                                    />
                                </Tab.Pane>

                                {/* ── D5 永久對策 ──────────────────────────── */}
                                <Tab.Pane eventKey="d5">
                                    {conflictNotice('D5')}
                                    <D5Pane
                                        action={d5Action} setAction={setD5Action}
                                        escapeAction={d5EscapeAction} setEscapeAction={setD5EscapeAction}
                                        simplified={isSimplified}
                                        plannedDate={d5PlannedDate} setPlannedDate={setD5PlannedDate}
                                        verifyPlan={d5VerifyPlan} setVerifyPlan={setD5VerifyPlan}
                                        readonly={isReadOnly}
                                        onSave={saveD5}
                                        saving={savingFor('D5')}
                                    />
                                </Tab.Pane>

                                {/* ── D6 實施驗證 ──────────────────────────── */}
                                <Tab.Pane eventKey="d6">
                                    {conflictNotice('D6')}
                                    <D6Pane
                                        implDate={d6ImplDate} setImplDate={setD6ImplDate}
                                        result={d6Result} setResult={setD6Result}
                                        verified={d6Verified} setVerified={setD6Verified}
                                        interimAction={d3NotRequired ? '' : d3Action}
                                        icaStatus={d6IcaStatus} setIcaStatus={setD6IcaStatus}
                                        icaRemovedDate={d6IcaRemovedDate} setIcaRemovedDate={setD6IcaRemovedDate}
                                        icaKeepReason={d6IcaKeepReason} setIcaKeepReason={setD6IcaKeepReason}
                                        icaRequired={!isSimplified}
                                        implDateRequired={!isSimplified}
                                        readonly={isReadOnly}
                                        capaId={capa.id}
                                        onSave={saveD6}
                                        saving={savingFor('D6')}
                                    />
                                </Tab.Pane>

                                {/* ── D7 橫向展開 ──────────────────────────── */}
                                <Tab.Pane eventKey="d7">
                                    {conflictNotice('D7')}
                                    <D7Pane
                                        actions={d7Actions}
                                        tasks={capa.tasks ?? []}
                                        inspectors={inspectors}
                                        readonly={isReadOnly}
                                        onToggle={toggleD7}
                                        onUpdateField={updateD7Field}
                                        notRequired={d7NotRequired} setNotRequired={setD7NotRequired}
                                        onSave={saveD7}
                                        saving={savingFor('D7')}
                                    />
                                </Tab.Pane>

                                {/* ── D8 結案確認 ──────────────────────────── */}
                                <Tab.Pane eventKey="d8">
                                    <D8Pane
                                        confirmation={d8Confirm} setConfirmation={setD8Confirm}
                                        closeGateData={closeGate.data}
                                        closeGateLoading={closeGate.isLoading}
                                        isClosed={isClosed}
                                        closeDate={capa.D8_close_date}
                                        onClose={() => setShowCloseConfirm(true)}
                                        closing={closeMut.isPending}
                                    />
                                    {isClosed && (
                                        <CapaFollowUpPanel
                                            key={capa.follow_up?.due ?? 'none'}
                                            followUp={capa.follow_up}
                                            submitting={followUpMut.isPending}
                                            onSubmit={(verdict, result) =>
                                                followUpMut.mutate({ id: capa.id, verdict, result })}
                                            onReopen={() => setShowReopen(true)}
                                        />
                                    )}
                                </Tab.Pane>
                            </Tab.Content>
                        </Tab.Container>
                    </>
                )}
            </Modal.Body>

            <Modal.Footer className="justify-content-between">
                <div className="small text-muted">
                    {capa && (
                        <>
                            <Badge bg={capa.rigor === '完整8D' ? 'primary' : 'info'} className="me-2">
                                {capa.rigor}
                            </Badge>
                            {capa.D0_severity && (
                                <Badge bg={CAPA_SEVERITY_VARIANT[capa.D0_severity] ?? 'secondary'}>
                                    {capa.D0_severity}
                                </Badge>
                            )}
                        </>
                    )}
                </div>
                <div className="d-flex gap-2">
                    {capa && !isLoading && (
                        <Button variant="outline-secondary" size="sm" onClick={() => setShowHistory(true)}>
                            <i className="bi bi-clock-history me-1" />
                            異動紀錄
                        </Button>
                    )}
                    {capa && !isLoading && isClosed && (
                        <PermissionAction permission="capa.close" reasonDisplay="tooltip">
                            <Button variant="outline-warning" size="sm" onClick={() => setShowReopen(true)}>
                                <i className="bi bi-arrow-counterclockwise me-1" />
                                重新開啟
                            </Button>
                        </PermissionAction>
                    )}
                    {capa && !isLoading && <ReportExportButtons capaId={capa.id} capaNo={capa.no} />}
                    <Button variant="secondary" onClick={handleHide}>關閉</Button>
                </div>
            </Modal.Footer>
            {capa && (
                <CapaHistoryDialog
                    show={showHistory}
                    capaId={capa.id}
                    capaNo={capa.no}
                    onHide={() => setShowHistory(false)}
                />
            )}
            {capa && (
                <CloseCapaDialog
                    show={showCloseConfirm}
                    capaNo={capa.no}
                    leaderName={capa.D1_leader_name}
                    sourceType={capa.source_type}
                    linkedComplaintCount={capa.linked_complaints?.length ?? 0}
                    confirmation={d8Confirm}
                    unsavedSteps={unsavedStepLabels}
                    submitting={closeMut.isPending}
                    onCancel={() => setShowCloseConfirm(false)}
                    onConfirm={handleClose8D}
                />
            )}
            {capa && (
                <ReopenCapaDialog
                    show={showReopen}
                    capaNo={capa.no}
                    submitting={reopenMut.isPending}
                    onCancel={() => setShowReopen(false)}
                    onConfirm={reason => reopenMut.mutate(
                        { id: capa.id, reason },
                        { onSuccess: () => setShowReopen(false) },
                    )}
                />
            )}
        </Modal>
    );
};

export default CAPAModal;
