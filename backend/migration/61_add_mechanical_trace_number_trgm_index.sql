-- ============================================================================
-- 61_add_mechanical_trace_number_trgm_index.sql
-- 機械性質追溯編號.編號 加上 pg_trgm GIN 索引
--
-- 背景：機械性質清單新增「擠製編號」「T4爐號」篩選，MechanicalService.get_list
--       以 EXISTS 子查詢對 機械性質追溯編號.編號 做 ILIKE 任意位置模糊比對。
--       前置萬用字元無法使用 btree，依 53 的慣例改建 gin_trgm_ops 索引。
--       （註解中勿寫百分比符號：ledger 經 psycopg2 執行，會被當成參數占位符。）
--       類型（擠製編號／T4爐號）的區分由既有的 ix_mech_trace_test_id 關聯後過濾即可。
--
-- pg_trgm 擴充已於 53 建立；此處 IF NOT EXISTS 可安全重複執行。
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS "idx_mech_trace_number_trgm"
    ON "機械性質追溯編號" USING gin ("編號" gin_trgm_ops);
