import AttachmentList from '../common/AttachmentList';
import AttachmentUploader from '../common/AttachmentUploader';

// 與後端 attachment_service.ENTITY_ALLOWED_FILE_TYPES['tolerance'] 保持一致
const TOLERANCE_ATTACHMENT_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'image/gif'];
const TOLERANCE_ATTACHMENT_LABELS = ['PDF', 'JPG', 'PNG', 'GIF'];

interface ToleranceAttachmentsProps {
    /** 公差主檔識別碼；新增中（尚未存檔）為 null */
    toleranceId: number | null;
    /** 可上傳／刪除（需 tolerance.manage）；查看模式為 false */
    editable?: boolean;
}

/** 公差資料的「廠商圖面／規格」附件區：清單（可預覽、下載）＋上傳按鍵 */
const ToleranceAttachments = ({ toleranceId, editable = false }: ToleranceAttachmentsProps) => (
    <div className="border rounded p-3 mb-3">
        <h6 className="mb-2"><i className="bi bi-paperclip me-1" />廠商圖面／規格</h6>
        {toleranceId ? (
            <>
                <AttachmentList entityType="tolerance" entityId={toleranceId} canDelete={editable} />
                {editable && (
                    <div className="mt-2">
                        <AttachmentUploader
                            entityType="tolerance"
                            entityId={toleranceId}
                            compact
                            buttonLabel="上傳圖面／規格"
                            allowedTypes={TOLERANCE_ATTACHMENT_TYPES}
                            typeLabels={TOLERANCE_ATTACHMENT_LABELS}
                        />
                    </div>
                )}
            </>
        ) : (
            <p className="small text-muted mb-0">請先儲存公差資料，再從「編輯」上傳廠商圖面或規格（PDF／圖片）。</p>
        )}
    </div>
);

export default ToleranceAttachments;
