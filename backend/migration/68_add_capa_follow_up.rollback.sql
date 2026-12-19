-- 回復 68：移除 CAPA 效果追蹤欄位（追蹤結果資料會一併刪除，操作日誌仍保留歷程）
DROP INDEX IF EXISTS "idx_capa_follow_up_due";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "效果追蹤人ID";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "效果追蹤完成日";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "效果追蹤判定";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "效果追蹤結果";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "效果追蹤日";
