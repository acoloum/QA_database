-- ============================================================================
-- 66_add_capa_keyword_search_trgm_indexes.sql
-- CAPA 清單關鍵字搜尋所需的 pg_trgm GIN 索引
--
-- 背景：CAPAService 清單新增關鍵字 q，以 ILIKE 任意位置模糊比對
--       8D單號、來源 NCMR 的單號／廠商／不良描述、來源客訴的單號／客戶／不良描述。
--       前置萬用字元無法使用 btree，依 53 的慣例改建 gin_trgm_ops 索引。
--       不合格品單.廠商、客訴紀錄.客戶 已由 54 建立，此處只補其餘欄位。
--       （註解中勿寫百分比符號：ledger 經 psycopg2 執行，會被當成參數占位符。）
--
-- pg_trgm 擴充已於 53 建立；IF NOT EXISTS 可安全重複執行。
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS "idx_capa_8d_number_trgm"
    ON "異常矯正單" USING gin ("8D單號" gin_trgm_ops);

CREATE INDEX IF NOT EXISTS "idx_ncmr_number_trgm"
    ON "不合格品單" USING gin ("NCMR單號" gin_trgm_ops);
CREATE INDEX IF NOT EXISTS "idx_ncmr_description_trgm"
    ON "不合格品單" USING gin ("不良描述" gin_trgm_ops);

CREATE INDEX IF NOT EXISTS "idx_complaint_no_trgm"
    ON "客訴紀錄" USING gin ("客訴單號" gin_trgm_ops);
CREATE INDEX IF NOT EXISTS "idx_complaint_description_trgm"
    ON "客訴紀錄" USING gin ("不良描述" gin_trgm_ops);
