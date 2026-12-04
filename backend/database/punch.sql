CREATE TABLE IF NOT EXISTS punch_imports (
    punch_import_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    file_name VARCHAR(255) NOT NULL,
    file_hash CHAR(64) NOT NULL UNIQUE,
    source_rows INTEGER NOT NULL,
    added_count INTEGER NOT NULL,
    skipped_count INTEGER NOT NULL,
    date_from DATE NOT NULL,
    date_to DATE NOT NULL,
    created_by UUID NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS punch_imports_created_idx
    ON punch_imports (created_at DESC);

-- Punch times are wall clock values from the card system, so they carry no time zone.
CREATE TABLE IF NOT EXISTS punches (
    punch_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    employee_code VARCHAR(100) NOT NULL
        CHECK (employee_code <> '' AND employee_code = upper(btrim(employee_code))),
    attendance_date DATE NOT NULL,
    first_punch TIMESTAMP,
    last_punch TIMESTAMP,
    card_name VARCHAR(200),
    punch_import_id UUID NOT NULL REFERENCES punch_imports(punch_import_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (employee_code, attendance_date),
    CHECK (COALESCE(first_punch, last_punch)::date = attendance_date),
    CHECK (first_punch IS NULL OR last_punch IS NULL OR last_punch >= first_punch)
);

CREATE INDEX IF NOT EXISTS punches_date_code_idx
    ON punches (attendance_date, employee_code);

CREATE INDEX IF NOT EXISTS punches_import_idx
    ON punches (punch_import_id);

-- The original upload, kept so HR can download exactly what was imported.
CREATE TABLE IF NOT EXISTS punch_files (
    punch_import_id UUID PRIMARY KEY REFERENCES punch_imports(punch_import_id) ON DELETE CASCADE,
    content BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
