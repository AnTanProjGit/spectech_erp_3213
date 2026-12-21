CREATE TABLE IF NOT EXISTS crm.attachments (
    id VARCHAR(64) PRIMARY KEY,
    branch_id VARCHAR(64) NOT NULL REFERENCES branch.branches(id),
    uploaded_by BIGINT NOT NULL REFERENCES meta.users(id),
    name TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('requisites', 'site_photo', 'other')),
    content BYTEA NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 10485760),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
