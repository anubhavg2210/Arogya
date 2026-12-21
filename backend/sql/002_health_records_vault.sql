-- Additive migration: Medical Document Vault metadata on health_records + isolated BYTEA file storage (RLS enabled)
ALTER TABLE health_records
    ADD COLUMN IF NOT EXISTS title TEXT,
    ADD COLUMN IF NOT EXISTS record_date DATE,
    ADD COLUMN IF NOT EXISTS original_filename TEXT,
    ADD COLUMN IF NOT EXISTS mime_type TEXT,
    ADD COLUMN IF NOT EXISTS file_size_bytes INTEGER,
    ADD COLUMN IF NOT EXISTS file_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS notes TEXT;

CREATE INDEX IF NOT EXISTS idx_health_records_member_date
    ON health_records(member_id, record_date DESC, uploaded_at DESC);

CREATE TABLE IF NOT EXISTS health_record_files (
    record_id UUID PRIMARY KEY REFERENCES health_records(record_id) ON DELETE CASCADE,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    file_sha256 TEXT NOT NULL,
    file_bytes BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE health_record_files ENABLE ROW LEVEL SECURITY;
