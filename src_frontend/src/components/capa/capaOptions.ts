import type { CAPASeverity } from '../../types';

// 嚴重度選項（D0 與簡化流程基本資訊共用）
export const SEVERITY_OPTIONS: { value: CAPASeverity; label: string }[] = [
    { value: 'Critical', label: 'Critical（緊急）' },
    { value: 'Major', label: 'Major（重要）' },
    { value: 'Minor', label: 'Minor（輕微）' },
];

// 嚴格度選項；步驟需與 hooks/useCapa.ts 的 RIGOR_STEPS 一致
export const RIGOR_OPTIONS: { value: string; label: string }[] = [
    { value: '完整8D', label: '完整 8D（D0-D8）' },
    { value: '簡化5D', label: '簡化 5D（D2-D6、D8）' },
];
