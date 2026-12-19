-- 回復 67：加回 D8 團隊表揚欄位（原資料全為空白，加回後為 NULL）
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "D8_團隊表揚" TEXT;
