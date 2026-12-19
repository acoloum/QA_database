import { useEffect, useMemo, useState } from 'react';

import { D_STEP_LABELS, RIGOR_STEPS } from '../../hooks/useCapa';
import { ApiError } from '../../services/apiError';
import type { CAPADetail, CAPAIcaStatus, CAPASeverity, D7Action } from '../../types';
import { createCapaDraft, type CapaDraftState } from './capaDraft';
import { toContainmentPayload, type ContainmentDraftRow } from './capaContainment';
import { targetDeadline } from './capaDeadline';
import { conflictFields, type CapaConflict, type ConflictField } from './capaConflict';

const SEVERITY_TO_RIGOR: Record<string, string> = {
    Critical: '完整8D',
    Major: '完整8D',
    Minor: '簡化5D',
};

const emptyDraft: CapaDraftState = {
    activeTab: 'd0',
    d0Symptom: '',
    d0Criteria: [],
    d0Severity: '',
    d0Rigor: '完整8D',
    d0Deadline: '',
    d0Emergency: '',
    d1Champion: '',
    d1Leader: '',
    d1Members: [],
    d2What: '',
    d2Where: '',
    d2When: '',
    d2Who: '',
    d2Why: '',
    d2How: '',
    d2HowMany: '',
    d3Action: '',
    d3EffDate: '',
    d3Verif: '',
    d3NotRequired: false,
    d3Containment: [],
    d4Tool: '5why',
    d4FiveWhy: [],
    d4Fishbone: {},
    d4RootCause: '',
    d4EscapeCause: '',
    d5Action: '',
    d5EscapeAction: '',
    d5PlannedDate: '',
    d5VerifyPlan: '',
    d6ImplDate: '',
    d6Result: '',
    d6Verified: false,
    d6IcaStatus: '',
    d6IcaRemovedDate: '',
    d6IcaKeepReason: '',
    d7Actions: [],
    d7NotRequired: false,
    d8Confirm: '',
};

/** 各分頁（與簡化流程基本資訊列）儲存時送出的內容；也用來判斷是否有未儲存的變更 */
export type DraftSection = 'D0' | 'D1' | 'D2' | 'D3' | 'D4' | 'D5' | 'D6' | 'D7' | 'D8' | 'basics';

const ALL_SECTIONS: DraftSection[] = ['D0', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8', 'basics'];

export const sectionPayload = (section: DraftSection, d: CapaDraftState): Record<string, unknown> => {
    switch (section) {
        case 'D0': return {
            D0_symptom: d.d0Symptom,
            D0_criteria: d.d0Criteria,
            D0_severity: d.d0Severity || null,
            D0_deadline: d.d0Deadline || null,
            D0_emergency_action: d.d0Emergency,
            rigor: d.d0Rigor,
        };
        case 'basics': return {
            D0_severity: d.d0Severity || null,
            rigor: d.d0Rigor,
            D0_deadline: d.d0Deadline || null,
            D1_leader_id: d.d1Leader || null,
        };
        case 'D1': return {
            D1_champion_id: d.d1Champion || null,
            D1_leader_id: d.d1Leader || null,
            D1_members: d.d1Members,
        };
        case 'D2': return {
            D2_what: d.d2What,
            D2_where: d.d2Where,
            D2_when: d.d2When,
            D2_who: d.d2Who,
            D2_why: d.d2Why,
            D2_how: d.d2How,
            D2_how_many: d.d2HowMany,
        };
        case 'D3': return {
            D3_action: d.d3Action,
            D3_effective_date: d.d3EffDate || null,
            D3_verification: d.d3Verif,
            D3_not_required: d.d3NotRequired,
            D3_containment: toContainmentPayload(d.d3Containment),
        };
        case 'D4': return {
            D4_tool: d.d4Tool,
            D4_five_why: d.d4Tool === '5why' ? d.d4FiveWhy : null,
            D4_fishbone: d.d4Tool === 'fishbone' ? d.d4Fishbone : null,
            D4_root_cause: d.d4RootCause,
            D4_escape_cause: d.d4EscapeCause,
        };
        case 'D5': return {
            D5_action: d.d5Action,
            D5_escape_action: d.d5EscapeAction,
            D5_planned_date: d.d5PlannedDate || null,
            D5_verify_plan: d.d5VerifyPlan,
        };
        case 'D6': return {
            D6_implement_date: d.d6ImplDate || null,
            D6_result: d.d6Result,
            D6_verified: d.d6Verified,
            D6_ica_status: d.d6IcaStatus || null,
            D6_ica_removed_date: d.d6IcaRemovedDate || null,
            D6_ica_keep_reason: d.d6IcaKeepReason,
        };
        case 'D7': return { D7_actions: d.d7Actions, D7_not_required: d.d7NotRequired };
        // D8 於結案時一併送出；列入比較是為了關閉視窗前提醒
        case 'D8': return { D8_confirmation: d.d8Confirm };
    }
};

const sameValue = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

const isSectionDirty = (section: DraftSection, draft: CapaDraftState, baseline: CapaDraftState) =>
    !sameValue(sectionPayload(section, draft), sectionPayload(section, baseline));

/**
 * 伺服器資料更新（例如儲存某一步後重新查詢）時合併草稿：
 * 使用者改過、尚未儲存的欄位保留草稿值，其餘欄位改用伺服器最新值；目前分頁不變。
 */
export const mergeDraft = (
    draft: CapaDraftState,
    baseline: CapaDraftState,
    next: CapaDraftState,
): CapaDraftState => {
    const merged = { ...next, activeTab: draft.activeTab };
    (Object.keys(next) as (keyof CapaDraftState)[]).forEach(key => {
        if (key !== 'activeTab' && !sameValue(draft[key], baseline[key])) {
            (merged as Record<string, unknown>)[key] = draft[key];
        }
    });
    return merged;
};

/** 各分頁目前採用的內容指紋，以及取得該指紋當下的伺服器內容（用來找出兩人都改過的欄位） */
interface SectionVersions {
    versions: Record<string, string>;
    versionBase: Partial<Record<DraftSection, CapaDraftState>>;
}

/**
 * 伺服器資料更新時決定各分頁要帶哪個內容指紋：
 * 使用者正在改、且內容與伺服器新值不同的分頁，沿用開始編輯時的指紋，
 * 這樣若別人在這段期間改了同一分頁，儲存時後端才會發現並拒絕；其餘分頁改用新指紋。
 */
export const mergeVersions = (
    draft: CapaDraftState,
    baseline: CapaDraftState,
    next: CapaDraftState,
    prev: SectionVersions,
    nextVersions: Record<string, string>,
): SectionVersions => {
    const versions = { ...nextVersions };
    const versionBase: SectionVersions['versionBase'] = {};
    ALL_SECTIONS.forEach(section => {
        const editing = isSectionDirty(section, draft, baseline) && isSectionDirty(section, draft, next);
        if (editing && prev.versions[section]) {
            versions[section] = prev.versions[section];
            versionBase[section] = prev.versionBase[section] ?? baseline;
        } else {
            versionBase[section] = next;
        }
    });
    return { versions, versionBase };
};

const freshVersions = (next: CapaDraftState, nextVersions: Record<string, string>): SectionVersions => ({
    versions: nextVersions,
    versionBase: Object.fromEntries(ALL_SECTIONS.map(s => [s, next])),
});

export interface ConflictDetails {
    version: string;
    editor: string | null;
    at: string | null;
}

/** 儲存被拒（分頁已被他人修改）時，後端回傳的最新指紋與最後修改者；其他錯誤回傳 null */
export const conflictDetails = (err: unknown): ConflictDetails | null => {
    if (!(err instanceof ApiError) || err.code !== 'CONFLICT') return null;
    const details = err.details ?? {};
    if (typeof details.current_version !== 'string') return null;
    return {
        version: details.current_version,
        editor: typeof details.last_editor === 'string' ? details.last_editor : null,
        at: typeof details.last_edited_at === 'string' ? details.last_edited_at : null,
    };
};

/** 提示框用：哪個分頁被他人改過、誰改的、兩人都改過哪些欄位 */
export interface SectionConflictView {
    editor: string | null;
    at: string | null;
    fields: ConflictField[];
}

interface DraftStore extends SectionVersions {
    draft: CapaDraftState;
    baseline: CapaDraftState;   // 最近一次從伺服器載入的內容
    loadedId: number | null;
    /** 儲存被拒的分頁；該分頁存檔成功或使用者關閉提示後移除 */
    conflicts: Partial<Record<DraftSection, CapaConflict>>;
}

export interface UseCapaDraftParams {
    capa?: CAPADetail | null;
    capaId: number | null;
    isClosed: boolean;
    /** 回傳 Promise 時，儲存因分頁已被他人修改而失敗，會改用最新指紋，再按一次儲存即可 */
    onUpdateStep: (id: number, data: Record<string, unknown>) => Promise<unknown> | void;
    onCloseCapa: (data: { id: number; D8_confirmation: string; follow_up_due: string | null }) => void;
}

export const useCapaDraft = ({
    capa,
    capaId,
    isClosed,
    onUpdateStep,
    onCloseCapa,
}: UseCapaDraftParams) => {
    const [store, setStore] = useState<DraftStore>({
        draft: emptyDraft, baseline: emptyDraft, loadedId: null, versions: {}, versionBase: {}, conflicts: {},
    });
    const { draft, baseline } = store;

    const setDraft = (update: (prev: CapaDraftState) => CapaDraftState) =>
        setStore(prev => ({ ...prev, draft: update(prev.draft) }));

    const setField = <K extends keyof CapaDraftState>(key: K, value: CapaDraftState[K]) => {
        setDraft(prev => ({ ...prev, [key]: value }));
    };

    useEffect(() => {
        if (!capa) return;
        let cancelled = false;
        queueMicrotask(() => {
            if (cancelled) return;
            const next = createCapaDraft(capa);
            const nextVersions = capa.section_versions ?? {};
            setStore(prev => prev.loadedId === capa.id
                ? {
                    draft: mergeDraft(prev.draft, prev.baseline, next),
                    baseline: next,
                    loadedId: capa.id,
                    ...mergeVersions(prev.draft, prev.baseline, next, prev, nextVersions),
                    conflicts: prev.conflicts,
                }
                : {
                    draft: next, baseline: next, loadedId: capa.id,
                    ...freshVersions(next, nextVersions), conflicts: {},
                });
        });
        return () => { cancelled = true; };
    }, [capa]);

    const handleSeverityChange = (value: CAPASeverity | '') => {
        const opened = capa?.created_at;
        setDraft(prev => {
            // 目標結案日仍是舊嚴重度自動帶入的值（或空白）才跟著重算；手動改過的保留（與後端規則一致）
            const followsSeverity = !prev.d0Deadline
                || prev.d0Deadline === targetDeadline(opened, prev.d0Severity);
            const nextDeadline = value && !isClosed && followsSeverity
                ? targetDeadline(opened, value) || prev.d0Deadline
                : prev.d0Deadline;
            return {
                ...prev,
                d0Severity: value,
                d0Rigor: value && !isClosed ? SEVERITY_TO_RIGOR[value] ?? '完整8D' : prev.d0Rigor,
                d0Deadline: nextDeadline,
            };
        });
    };

    const steps = useMemo(
        () => RIGOR_STEPS[draft.d0Rigor] ?? [0, 1, 2, 3, 4, 5, 6, 7, 8],
        [draft.d0Rigor],
    );

    const saveSection = (section: DraftSection) => {
        if (!capaId) return;
        // step 讓後端記錄「使用者已確認此步驟」（D0／D2 有預填，需儲存過才算完成）
        const payload: Record<string, unknown> = { step: section, ...sectionPayload(section, draft) };
        const baseVersion = store.versions[section];
        if (baseVersion) payload.base_version = baseVersion;
        Promise.resolve(onUpdateStep(capaId, payload)).then(
            () => dismissConflict(section),
            err => {
                // 已被他人修改：改用最新指紋（畫面會重新載入並保留尚未儲存的修改），
                // 並記下開始編輯時的內容，提示框據此列出兩人都改過的欄位
                const conflict = conflictDetails(err);
                if (!conflict) return;
                setStore(prev => ({
                    ...prev,
                    versions: { ...prev.versions, [section]: conflict.version },
                    conflicts: {
                        ...prev.conflicts,
                        [section]: {
                            section,
                            editor: conflict.editor,
                            at: conflict.at,
                            base: prev.versionBase[section] ?? prev.baseline,
                        },
                    },
                }));
            },
        );
    };

    const dismissConflict = (section: DraftSection) => {
        setStore(prev => {
            if (!prev.conflicts[section]) return prev;
            const conflicts = { ...prev.conflicts };
            delete conflicts[section];
            return { ...prev, conflicts };
        });
    };

    /** 某分頁的衝突提示內容；沒有衝突時為 null（欄位清單以最新的伺服器內容即時計算） */
    const sectionConflict = (section: DraftSection): SectionConflictView | null => {
        const conflict = store.conflicts[section];
        if (!conflict) return null;
        return {
            editor: conflict.editor,
            at: conflict.at,
            fields: conflictFields(conflict, draft, baseline),
        };
    };

    /** 把某欄位換成對方（伺服器最新）的內容 */
    const applyTheirs = (key: ConflictField['key']) => {
        setDraft(prev => ({ ...prev, [key]: baseline[key] }));
    };

    const toggleD7 = (idx: number, checked: boolean) => {
        setDraft(prev => ({
            ...prev,
            d7Actions: prev.d7Actions.map((action, i) => i === idx ? { ...action, checked } : action),
        }));
    };

    const updateD7Field = (idx: number, field: keyof D7Action, value: unknown) => {
        setDraft(prev => ({
            ...prev,
            d7Actions: prev.d7Actions.map((action, i) => i === idx ? { ...action, [field]: value } : action),
        }));
    };

    const handleClose8D = (followUpDue: string | null = null) => {
        if (!capaId || !draft.d8Confirm.trim()) return;
        onCloseCapa({ id: capaId, D8_confirmation: draft.d8Confirm, follow_up_due: followUpDue });
    };

    const stepDone = (n: number) =>
        capa?.progress?.step_status?.[String(n)] === true;   // 後端鍵為 '0'~'8'

    // 尚未載入（loadedId 為 null）時不算有變更
    const sectionDirty = (section: DraftSection) =>
        store.loadedId !== null && isSectionDirty(section, draft, baseline);
    const stepDirty = (n: number) => sectionDirty(`D${n}` as DraftSection);
    const hasUnsavedChanges = ALL_SECTIONS.some(sectionDirty);
    // 結案前提醒用：D8 效果確認會隨結案送出，不算未儲存
    const unsavedStepLabels = [
        ...(sectionDirty('basics') ? ['基本資訊'] : []),
        ...steps.filter(n => n !== 8 && stepDirty(n)).map(n => D_STEP_LABELS[n]),
    ];

    return {
        ...draft,
        steps,
        stepDone,
        stepDirty,
        basicsDirty: sectionDirty('basics'),
        hasUnsavedChanges,
        unsavedStepLabels,
        handleSeverityChange,
        toggleD7,
        updateD7Field,
        handleClose8D,
        sectionConflict,
        dismissConflict,
        applyTheirs,
        saveD0: () => saveSection('D0'),
        // 簡化流程的基本資訊列：嚴重度、嚴格度、期限與負責人一次儲存
        saveBasics: () => saveSection('basics'),
        saveD1: () => saveSection('D1'),
        saveD2: () => saveSection('D2'),
        saveD3: () => saveSection('D3'),
        saveD4: () => saveSection('D4'),
        saveD5: () => saveSection('D5'),
        saveD6: () => saveSection('D6'),
        saveD7: () => saveSection('D7'),
        setActiveTab: (value: string) => setField('activeTab', value),
        setD0Symptom: (value: string) => setField('d0Symptom', value),
        setD0Criteria: (value: string[]) => setField('d0Criteria', value),
        setD0Rigor: (value: string) => setField('d0Rigor', value),
        setD0Deadline: (value: string) => setField('d0Deadline', value),
        setD0Emergency: (value: string) => setField('d0Emergency', value),
        setD1Champion: (value: number | '') => setField('d1Champion', value),
        setD1Leader: (value: number | '') => setField('d1Leader', value),
        setD1Members: (value: number[]) => setField('d1Members', value),
        setD2What: (value: string) => setField('d2What', value),
        setD2Where: (value: string) => setField('d2Where', value),
        setD2When: (value: string) => setField('d2When', value),
        setD2Who: (value: string) => setField('d2Who', value),
        setD2Why: (value: string) => setField('d2Why', value),
        setD2How: (value: string) => setField('d2How', value),
        setD2HowMany: (value: string) => setField('d2HowMany', value),
        setD3Action: (value: string) => setField('d3Action', value),
        setD3EffDate: (value: string) => setField('d3EffDate', value),
        setD3Verif: (value: string) => setField('d3Verif', value),
        setD3NotRequired: (value: boolean) => setField('d3NotRequired', value),
        setD3Containment: (value: ContainmentDraftRow[]) => setField('d3Containment', value),
        setD4Tool: (value: string) => setField('d4Tool', value),
        setD4FiveWhy: (value: { why: string; answer: string }[]) => setField('d4FiveWhy', value),
        setD4Fishbone: (value: Record<string, string[]>) => setField('d4Fishbone', value),
        setD4RootCause: (value: string) => setField('d4RootCause', value),
        setD4EscapeCause: (value: string) => setField('d4EscapeCause', value),
        setD5Action: (value: string) => setField('d5Action', value),
        setD5EscapeAction: (value: string) => setField('d5EscapeAction', value),
        setD5PlannedDate: (value: string) => setField('d5PlannedDate', value),
        setD5VerifyPlan: (value: string) => setField('d5VerifyPlan', value),
        setD6ImplDate: (value: string) => setField('d6ImplDate', value),
        setD6Result: (value: string) => setField('d6Result', value),
        setD6Verified: (value: boolean) => setField('d6Verified', value),
        setD6IcaStatus: (value: CAPAIcaStatus | '') => setField('d6IcaStatus', value),
        setD6IcaRemovedDate: (value: string) => setField('d6IcaRemovedDate', value),
        setD6IcaKeepReason: (value: string) => setField('d6IcaKeepReason', value),
        setD7NotRequired: (value: boolean) => setField('d7NotRequired', value),
        setD8Confirm: (value: string) => setField('d8Confirm', value),
    };
};
