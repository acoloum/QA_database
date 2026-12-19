-- ============================================================================
-- 65_add_capa_containment_and_ica_removal.sql
-- 異常矯正單 新增 D3 圍堵數量表與 D6 暫時對策處置
--
-- 背景：D3 需以各地點（廠內庫存、在製品、在途、客戶端…）的可疑／已檢／不良數量
--       證明圍堵有效；永久對策驗證後，D6 需記錄暫時對策已解除（日期）或持續保留（原因）。
--       完整 8D 新單據（已確認步驟不為 NULL）若 D3 有暫時對策，須完成處置才可結案；
--       舊單據與簡化5D 不受影響。可重複執行。
-- ============================================================================

ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "D3_圍堵數量" jsonb;
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "D6_暫時對策處置" varchar(10);
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "D6_暫時對策解除日" date;
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "D6_暫時對策保留原因" text;
