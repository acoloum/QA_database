-- 回復 62：移除「D3_不需暫時對策」欄位（已勾選的資料會一併遺失）
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D3_不需暫時對策";
