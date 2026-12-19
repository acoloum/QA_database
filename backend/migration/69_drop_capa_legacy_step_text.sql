-- ============================================================================
-- 69_drop_capa_legacy_step_text.sql
-- 移除 CAPA 舊版 D2–D7 單欄文字欄位（先把內容併入新欄位）
--
-- 背景：8D 改版後各步驟改用結構化欄位（D2_What、D3_對策內容、D4_根本原因、D5_對策內容、
--       D6_驗證結果、D7_橫展類型），舊欄位只剩少數舊單據有資料，且畫面與報表多半不讀。
--       正式庫盤點：D2_問題描述 8 筆、D6_成效驗證 8 筆的內容在新欄位幾乎都是空白；
--       D3 8 筆與新欄位相同；D4 1 筆不同；D5、D7 全為空白。
--
-- 做法（每組舊→新）：
--   1. 新欄位空白、舊欄位有內容 → 直接搬入。
--   2. 兩者都有內容且新欄位不含舊內容 → 附加到新欄位後面並標示「（舊版…）」。
--      舊內容去掉數字、空白與標點後為空者（例如只有「1、」）視為無內容，不附加。
--   3. D7_預防再發 沒有對應的文字欄位；若仍有內容則中止，避免資料遺失。
--   4. 刪除 6 個舊欄位。
-- 可重複執行（欄位已刪除時，搬移步驟會被跳過）。
-- ============================================================================

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D7_預防再發') THEN
        IF EXISTS (SELECT 1 FROM "異常矯正單" WHERE coalesce(trim("D7_預防再發"), '') <> '') THEN
            RAISE EXCEPTION '異常矯正單.D7_預防再發 仍有資料，請先人工搬移後再執行 69';
        END IF;
    END IF;
END $$;

-- D2_問題描述 → D2_What
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D2_問題描述') THEN
        UPDATE "異常矯正單" SET "D2_What" = "D2_問題描述"
         WHERE coalesce(trim("D2_What"), '') = '' AND coalesce(trim("D2_問題描述"), '') <> '';
        UPDATE "異常矯正單" SET "D2_What" = "D2_What" || E'\n\n（舊版問題描述）\n' || trim("D2_問題描述")
         WHERE coalesce(trim("D2_What"), '') <> ''
           AND regexp_replace(coalesce("D2_問題描述", ''), '[[:digit:][:space:][:punct:]、，。；：（）]', '', 'g') <> ''
           AND position(trim("D2_問題描述") in "D2_What") = 0;
    END IF;
END $$;

-- D3_暫時對策 → D3_對策內容
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D3_暫時對策') THEN
        UPDATE "異常矯正單" SET "D3_對策內容" = "D3_暫時對策"
         WHERE coalesce(trim("D3_對策內容"), '') = '' AND coalesce(trim("D3_暫時對策"), '') <> '';
        UPDATE "異常矯正單" SET "D3_對策內容" = "D3_對策內容" || E'\n\n（舊版暫時對策）\n' || trim("D3_暫時對策")
         WHERE coalesce(trim("D3_對策內容"), '') <> ''
           AND regexp_replace(coalesce("D3_暫時對策", ''), '[[:digit:][:space:][:punct:]、，。；：（）]', '', 'g') <> ''
           AND position(trim("D3_暫時對策") in "D3_對策內容") = 0;
    END IF;
END $$;

-- D4_真因分析 → D4_根本原因
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D4_真因分析') THEN
        UPDATE "異常矯正單" SET "D4_根本原因" = "D4_真因分析"
         WHERE coalesce(trim("D4_根本原因"), '') = '' AND coalesce(trim("D4_真因分析"), '') <> '';
        UPDATE "異常矯正單" SET "D4_根本原因" = "D4_根本原因" || E'\n\n（舊版真因分析）\n' || trim("D4_真因分析")
         WHERE coalesce(trim("D4_根本原因"), '') <> ''
           AND regexp_replace(coalesce("D4_真因分析", ''), '[[:digit:][:space:][:punct:]、，。；：（）]', '', 'g') <> ''
           AND position(trim("D4_真因分析") in "D4_根本原因") = 0;
    END IF;
END $$;

-- D5_永久對策 → D5_對策內容
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D5_永久對策') THEN
        UPDATE "異常矯正單" SET "D5_對策內容" = "D5_永久對策"
         WHERE coalesce(trim("D5_對策內容"), '') = '' AND coalesce(trim("D5_永久對策"), '') <> '';
        UPDATE "異常矯正單" SET "D5_對策內容" = "D5_對策內容" || E'\n\n（舊版永久對策）\n' || trim("D5_永久對策")
         WHERE coalesce(trim("D5_對策內容"), '') <> ''
           AND regexp_replace(coalesce("D5_永久對策", ''), '[[:digit:][:space:][:punct:]、，。；：（）]', '', 'g') <> ''
           AND position(trim("D5_永久對策") in "D5_對策內容") = 0;
    END IF;
END $$;

-- D6_成效驗證 → D6_驗證結果
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = '異常矯正單' AND column_name = 'D6_成效驗證') THEN
        UPDATE "異常矯正單" SET "D6_驗證結果" = "D6_成效驗證"
         WHERE coalesce(trim("D6_驗證結果"), '') = '' AND coalesce(trim("D6_成效驗證"), '') <> '';
        UPDATE "異常矯正單" SET "D6_驗證結果" = "D6_驗證結果" || E'\n\n（舊版成效驗證）\n' || trim("D6_成效驗證")
         WHERE coalesce(trim("D6_驗證結果"), '') <> ''
           AND regexp_replace(coalesce("D6_成效驗證", ''), '[[:digit:][:space:][:punct:]、，。；：（）]', '', 'g') <> ''
           AND position(trim("D6_成效驗證") in "D6_驗證結果") = 0;
    END IF;
END $$;

ALTER TABLE "異常矯正單"
    DROP COLUMN IF EXISTS "D2_問題描述",
    DROP COLUMN IF EXISTS "D3_暫時對策",
    DROP COLUMN IF EXISTS "D4_真因分析",
    DROP COLUMN IF EXISTS "D5_永久對策",
    DROP COLUMN IF EXISTS "D6_成效驗證",
    DROP COLUMN IF EXISTS "D7_預防再發";
