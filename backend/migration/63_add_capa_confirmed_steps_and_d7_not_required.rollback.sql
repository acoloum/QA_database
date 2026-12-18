-- 回復 63：移除「已確認步驟」與「D7_無需橫展」（已記錄的確認狀態會一併遺失）
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D7_無需橫展";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "已確認步驟";
