-- 回復 66：移除 CAPA 關鍵字搜尋的 pg_trgm 索引（不影響資料）
DROP INDEX IF EXISTS "idx_complaint_description_trgm";
DROP INDEX IF EXISTS "idx_complaint_no_trgm";
DROP INDEX IF EXISTS "idx_ncmr_description_trgm";
DROP INDEX IF EXISTS "idx_ncmr_number_trgm";
DROP INDEX IF EXISTS "idx_capa_8d_number_trgm";
