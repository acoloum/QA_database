-- ============================================================================
-- 68_add_capa_follow_up.sql
-- 異常矯正單 新增結案後效果追蹤
--
-- 背景：D8 效果確認在結案當下填寫，但對策是否真的有效常需一段時間後才看得出來。
--       結案時可選填「效果追蹤日」（預設結案後 90 天），到期前於儀表板提醒，
--       由具結案權限者回頭登錄追蹤結果與判定（有效／再發生）；再發生時可重新開啟。
--       重新開啟會清除追蹤欄位（歷程保留於操作日誌）。舊單據皆為 NULL，不受影響。可重複執行。
-- ============================================================================

ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "效果追蹤日" date;
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "效果追蹤結果" text;
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "效果追蹤判定" varchar(10);
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "效果追蹤完成日" date;
ALTER TABLE "異常矯正單" ADD COLUMN IF NOT EXISTS "效果追蹤人ID" integer
    REFERENCES "使用者"("識別碼");

-- 儀表板「待效果追蹤」依追蹤日查詢
CREATE INDEX IF NOT EXISTS "idx_capa_follow_up_due" ON "異常矯正單" ("效果追蹤日");
