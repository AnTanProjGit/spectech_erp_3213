CREATE TABLE IF NOT EXISTS meta.meter_ocr_models (
    name VARCHAR(64) PRIMARY KEY,
    weights BYTEA NOT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meta.meter_ocr_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    model VARCHAR(64) REFERENCES meta.meter_ocr_models(name),
    min_confidence DOUBLE PRECISION NOT NULL CHECK (min_confidence BETWEEN 0 AND 1),
    saved_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS forms.meter_ocr_readings (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES meta.users(id),
    equipment_id VARCHAR(64) REFERENCES fleet.equipment(id),
    branch_id VARCHAR(64) REFERENCES branch.branches(id),
    shift_date DATE,
    shift_id VARCHAR(64) REFERENCES forms.shift_reports(id) ON DELETE SET NULL,
    target VARCHAR(5) NOT NULL CHECK (target IN ('start', 'stop')),
    value DOUBLE PRECISION NOT NULL CHECK (value >= 0),
    confidence DOUBLE PRECISION NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    model VARCHAR(64) NOT NULL REFERENCES meta.meter_ocr_models(name),
    image BYTEA NOT NULL,
    saved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_at TIMESTAMPTZ,
    UNIQUE (shift_id, target)
);

ALTER TABLE forms.meter_ocr_readings
    ADD COLUMN IF NOT EXISTS edited_image BYTEA,
    ADD COLUMN IF NOT EXISTS image_edited_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS image_edited_by BIGINT REFERENCES meta.users(id) ON DELETE SET NULL;
