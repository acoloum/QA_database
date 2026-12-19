-- 回復 64：移除 D0 緊急應對措施、D4 流出原因、D5 流出對策（已填內容會一併遺失）
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D5_流出對策";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D4_流出原因";
ALTER TABLE "異常矯正單" DROP COLUMN IF EXISTS "D0_緊急應對措施";
