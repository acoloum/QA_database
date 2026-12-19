-- 回復 65：移除 D3 圍堵數量與 D6 暫時對策處置欄位（已填內容會一併遺失）
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D6_暫時對策保留原因";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D6_暫時對策解除日";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D6_暫時對策處置";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D3_圍堵數量";
