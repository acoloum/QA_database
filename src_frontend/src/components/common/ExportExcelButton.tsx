import { Button, Spinner } from 'react-bootstrap';

interface ExportExcelButtonProps {
    onClick: () => void;
    isExporting: boolean;
    /** 目前篩選後沒有資料時停用，避免下載空檔 */
    disabled?: boolean;
    size?: 'sm' | 'lg';
    className?: string;
}

/** 列表頁共用的「匯出 Excel」按鈕：匯出期間顯示轉圈並停用，避免重複下載。 */
const ExportExcelButton = ({ onClick, isExporting, disabled = false, size, className }: ExportExcelButtonProps) => (
    <Button
        variant="outline-success"
        size={size}
        className={className}
        onClick={onClick}
        disabled={disabled || isExporting}
        title="依目前篩選條件匯出全部資料（不限目前頁）"
    >
        {isExporting
            ? <Spinner as="span" animation="border" size="sm" className="me-1" aria-hidden="true" />
            : <i className="bi bi-file-earmark-excel me-1" />}
        {isExporting ? '匯出中…' : '匯出 Excel'}
    </Button>
);

export default ExportExcelButton;
