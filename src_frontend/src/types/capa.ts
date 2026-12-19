// ── CAPA 重設計（D0-D8）──────────────────────────────────────
import type { ActionTask } from './task';

export type CAPASeverity = 'Critical' | 'Major' | 'Minor';
export type CAPARigor = '完整8D' | '簡化5D';
export type CAPAStatus = '進行中' | '已結案';

export interface D7Action {
    type: string;
    checked: boolean;
    assignee_id?: number | null;
    due_date?: string | null;
    description?: string;
    part_nos?: string;
}

export interface CAPAProgress {
    total_steps: number;
    completed_steps: number;
    percent: number;
    step_status: Record<string, boolean>;   // 鍵為步驟編號字串 '0'~'8'
}

export interface CAPALinkedComplaint {
    id: number;
    complaint_no: string;
    customer: string;
    material: string | null;
    spec: string | null;
    status: string;
}

export interface CAPADetail {
    id: number;
    no: string;
    /** 各分頁（D0–D7、basics）的內容指紋；儲存時帶回，分頁已被他人修改會被拒絕（409） */
    section_versions?: Record<string, string>;
    source_type: string;
    source_id: number;
    source_info: Record<string, string | null>;
    /** 共用此 CAPA 的所有客訴（含來源客訴）；舊資料或 NCMR 來源可能為空 */
    linked_complaints?: CAPALinkedComplaint[];
    rigor: CAPARigor;
    status: CAPAStatus;
    progress: CAPAProgress;
    D0_symptom?: string | null;
    D0_criteria?: string[] | null;
    D0_severity?: CAPASeverity | null;
    D0_deadline?: string | null;
    D0_emergency_action?: string | null;
    D1_champion_id?: number | null;
    D1_leader_id?: number | null;
    D1_members?: number[] | null;
    D1_leader_name?: string | null;
    D1_champion_name?: string | null;
    D2_what?: string | null;
    D2_where?: string | null;
    D2_when?: string | null;
    D2_who?: string | null;
    D2_why?: string | null;
    D2_how?: string | null;
    D2_how_many?: string | null;
    D3_action?: string | null;
    D3_effective_date?: string | null;
    D3_verification?: string | null;
    D3_not_required?: boolean;
    D3_containment?: CAPAContainmentRow[];
    D4_tool?: string | null;
    D4_five_why?: unknown[] | null;
    D4_fishbone?: Record<string, string[]> | null;
    D4_root_cause?: string | null;      // 完整 8D 為發生原因
    D4_escape_cause?: string | null;
    D5_action?: string | null;          // 完整 8D 為針對發生原因的對策
    D5_escape_action?: string | null;
    D5_planned_date?: string | null;
    D5_verify_plan?: string | null;
    D6_implement_date?: string | null;
    D6_result?: string | null;
    D6_verified?: boolean;
    D6_ica_status?: CAPAIcaStatus | null;
    D6_ica_removed_date?: string | null;
    D6_ica_keep_reason?: string | null;
    D7_actions?: D7Action[];
    D7_not_required?: boolean;
    tasks?: ActionTask[];
    D8_close_date?: string | null;
    D8_confirmation?: string | null;
    created_at?: string;
    closed_at?: string | null;
    reopen_history?: CAPAReopenRecord[];
    /** 結案後效果追蹤；due 為 null 表示結案時未設定 */
    follow_up?: CAPAFollowUp;
}

/** 同類問題（來源單特徵相同的其他 CAPA） */
export interface CAPASimilarItem {
    id: number;
    no: string;
    status: CAPAStatus;
    created_at: string | null;
    close_date: string | null;
    source_type: 'ncmr' | 'complaint';
    source_no: string | null;
    party: string | null;
    material: string | null;
    spec: string | null;
    defect_category: string | null;
    description: string | null;
    /** 例：同廠商／客戶、同材質、同規格、同不良類別 */
    reasons: string[];
    root_cause: string | null;
    action: string | null;
    follow_up_verdict: '有效' | '再發生' | null;
}

/** 結案後效果追蹤 */
export interface CAPAFollowUp {
    due: string | null;
    verdict: '有效' | '再發生' | null;
    result: string | null;
    done_date: string | null;
    by: string | null;
}

/** 異動歷程的單一欄位變更（值已轉為顯示文字，空值為空字串） */
export interface CAPAHistoryChange {
    field: string;
    label: string;
    old: string;
    new: string;
}

/** CAPA 異動歷程（新到舊） */
export interface CAPAHistoryEntry {
    id: number;
    at: string | null;
    user: string | null;
    action: string;
    action_label: string;
    step: string | null;
    changes: CAPAHistoryChange[];
    note: string | null;
}

/** 重新開啟紀錄（新到舊） */
export interface CAPAReopenRecord {
    reopened_at: string | null;
    user: string | null;
    reason: string | null;
    previous_close_date: string | null;
}

export interface CAPAListItem {
    id: number;
    no: string;
    source_type: string;
    source_id: number;
    rigor: CAPARigor;
    status: CAPAStatus;
    severity?: string | null;
    owner?: string;
    create_date?: string;
    deadline?: string | null;
    /** 進行中單據距目標結案日的天數（負數為逾期）；已結案或未設定為 null */
    days_to_deadline?: number | null;
    progress_percent: number;
    vendor?: string | null;
    ncmr_description?: string | null;
    follow_up_due?: string | null;
    follow_up_verdict?: '有效' | '再發生' | null;
    /** 已結案且尚未登錄追蹤時距追蹤日的天數（負數為逾期）；其餘為 null */
    days_to_follow_up?: number | null;
}

export interface VendorPerformance {
  id: number;
  vendor_id: number;
  vendor_name?: string;
  period: string;
  inspection_count: number;
  defect_count: number;
  defect_rate: number;
  capa_count: number;
  avg_capa_days?: number | null;
  complaint_count: number;
  score: number;
  calculated_at?: string;
}

/** D3 各地點圍堵數量 */
export interface CAPAContainmentRow {
    location: string;
    suspect_qty: number | null;
    inspected_qty: number | null;
    ng_qty: number | null;
    disposition: string;
}

/** D6 暫時對策處置 */
export type CAPAIcaStatus = '已解除' | '持續保留';
