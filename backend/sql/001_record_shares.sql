-- Additive migration: Temporary QR-based doctor sharing tables (RLS enabled)
CREATE TABLE IF NOT EXISTS record_shares (
    share_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    member_id UUID NOT NULL REFERENCES family_members(member_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    token_hint TEXT NOT NULL,
    label TEXT,
    patient_display_name TEXT NOT NULL,
    include_basic_profile BOOLEAN NOT NULL DEFAULT false,
    basic_profile_json JSONB,
    shared_records_json JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    access_count INTEGER NOT NULL DEFAULT 0,
    last_accessed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_record_shares_user_id
    ON record_shares(user_id);
CREATE INDEX IF NOT EXISTS idx_record_shares_member_id
    ON record_shares(member_id);

CREATE TABLE IF NOT EXISTS record_share_access_logs (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    share_id UUID NOT NULL REFERENCES record_shares(share_id) ON DELETE CASCADE,
    accessed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    viewer_agent TEXT,
    ip_hash TEXT
);

CREATE INDEX IF NOT EXISTS idx_record_share_access_logs_share_id
    ON record_share_access_logs(share_id, accessed_at DESC);

ALTER TABLE record_shares ENABLE ROW LEVEL SECURITY;
ALTER TABLE record_share_access_logs ENABLE ROW LEVEL SECURITY;
