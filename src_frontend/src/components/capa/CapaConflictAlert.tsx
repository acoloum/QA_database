import { Alert, Button } from 'react-bootstrap';

import { formatTheirs } from './capaConflict';
import type { SectionConflictView } from './useCapaDraft';

export interface CapaConflictAlertProps {
    conflict: SectionConflictView;
    personName: (id: number) => string;
    readonly: boolean;
    onApplyTheirs: (key: SectionConflictView['fields'][number]['key']) => void;
    onShowHistory: () => void;
    onDismiss: () => void;
}

/**
 * 儲存被拒（此分頁已被他人修改）後的提示：列出兩人都改過的欄位與對方的內容，
 * 可逐欄改用對方的內容；此分頁存檔成功或關閉後消失。
 */
const CapaConflictAlert = ({
    conflict, personName, readonly, onApplyTheirs, onShowHistory, onDismiss,
}: CapaConflictAlertProps) => {
    const who = conflict.editor ?? '其他人';
    const when = conflict.at ? `（${conflict.at}）` : '';
    return (
        <Alert variant="warning" className="py-2 small" dismissible onClose={onDismiss}>
            <div className="fw-semibold mb-1">
                <i className="bi bi-exclamation-triangle me-1" />
                {who}{when} 也修改了這個分頁，畫面已載入對方的內容。
            </div>
            {conflict.fields.length > 0 ? (
                <>
                    <div className="mb-1">以下欄位你們都改過，目前顯示的是你的內容：</div>
                    <ul className="mb-2 ps-3">
                        {conflict.fields.map(field => (
                            <li key={field.key} className="mb-1">
                                <span className="fw-semibold">{field.label}</span>：{who}寫的是
                                「<span className="text-break">{formatTheirs(field.key, field.theirs, personName)}</span>」
                                {!readonly && (
                                    <Button
                                        variant="link"
                                        size="sm"
                                        className="py-0 px-1 align-baseline"
                                        onClick={() => onApplyTheirs(field.key)}
                                    >
                                        改用{who}的內容
                                    </Button>
                                )}
                            </li>
                        ))}
                    </ul>
                </>
            ) : (
                <div className="mb-2">你改的欄位{who}沒有動到。</div>
            )}
            <div className="d-flex flex-wrap align-items-center gap-2">
                <span>確認內容後再按「儲存」。</span>
                <Button variant="outline-secondary" size="sm" className="py-0" onClick={onShowHistory}>
                    <i className="bi bi-clock-history me-1" />
                    查看異動紀錄
                </Button>
            </div>
        </Alert>
    );
};

export default CapaConflictAlert;
