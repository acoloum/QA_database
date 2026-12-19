/** D8 效果確認範本（與後端 capa_service.EFFECTIVENESS_TEMPLATE 一致） */
export const EFFECTIVENESS_TEMPLATE = '追蹤期間／批數：\n追蹤結果：\n是否再發生：';

/** 是否有實質內容：只帶入範本標題（每行冒號後皆空白）視為未填 */
export const effectivenessFilled = (text: string | null | undefined) => {
    const lines = (text ?? '').split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    return lines.some(l => !(l.endsWith('：') || l.endsWith(':')));
};
