-- Migration 61 rollback：移除 機械性質追溯編號.編號 的 pg_trgm GIN 索引。
DROP INDEX IF EXISTS "idx_mech_trace_number_trgm";
