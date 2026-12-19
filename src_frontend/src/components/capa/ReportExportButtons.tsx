import { useState } from 'react';
import { Button, Spinner } from 'react-bootstrap';
import toast from 'react-hot-toast';

import { download8DReport } from '../../hooks/useCapa';

type ReportFormat = 'excel' | 'pdf';

const FORMATS: Array<{ format: ReportFormat; label: string; variant: string; icon: string }> = [
    { format: 'excel', label: 'Excel', variant: 'outline-success', icon: 'bi-file-earmark-excel' },
    { format: 'pdf', label: 'PDF', variant: 'outline-danger', icon: 'bi-file-earmark-pdf' },
];

/** 8D 報告匯出按鈕：下載中兩顆按鈕都停用，避免連點重複下載。 */
const ReportExportButtons = ({ capaId, capaNo }: { capaId: number; capaNo?: string | null }) => {
    const [exporting, setExporting] = useState<ReportFormat | null>(null);

    const handleExport = async (format: ReportFormat, label: string) => {
        if (exporting) return;
        setExporting(format);
        try {
            await download8DReport(capaId, format, capaNo);
        } catch {
            toast.error(`${label} 匯出失敗`);
        } finally {
            setExporting(null);
        }
    };

    return (
        <>
            {FORMATS.map(({ format, label, variant, icon }) => (
                <Button
                    key={format}
                    variant={variant}
                    size="sm"
                    disabled={exporting !== null}
                    aria-busy={exporting === format}
                    onClick={() => handleExport(format, label)}
                >
                    {exporting === format ? (
                        <><Spinner animation="border" size="sm" className="me-1" />{label} 匯出中…</>
                    ) : (
                        <><i className={`bi ${icon} me-1`} />匯出 {label}</>
                    )}
                </Button>
            ))}
        </>
    );
};

export default ReportExportButtons;
