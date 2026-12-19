-- 回復 69：加回舊版 D2–D7 文字欄位（內容已併入新欄位，加回後為 NULL，不會自動拆回）
ALTER TABLE "異常矯正單"
    ADD COLUMN IF NOT EXISTS "D2_問題描述" text,
    ADD COLUMN IF NOT EXISTS "D3_暫時對策" text,
    ADD COLUMN IF NOT EXISTS "D4_真因分析" text,
    ADD COLUMN IF NOT EXISTS "D5_永久對策" text,
    ADD COLUMN IF NOT EXISTS "D6_成效驗證" text,
    ADD COLUMN IF NOT EXISTS "D7_預防再發" text;
