CREATE TABLE IF NOT EXISTS roster_versions (
    roster_version_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    effective_from DATE NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_hash CHAR(64) NOT NULL,
    employee_count INTEGER NOT NULL CHECK (employee_count BETWEEN 1 AND 20000),
    manager_count INTEGER NOT NULL DEFAULT 0,
    upload_issues JSONB NOT NULL DEFAULT '[]',
    created_by UUID NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (effective_from, file_hash)
);

CREATE INDEX IF NOT EXISTS roster_versions_effective_idx
    ON roster_versions (effective_from DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS roster_employees (
    roster_employee_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    roster_version_id UUID NOT NULL REFERENCES roster_versions(roster_version_id) ON DELETE CASCADE,
    employee_code VARCHAR(100) NOT NULL
        CHECK (employee_code <> '' AND employee_code = upper(btrim(employee_code))),
    employee_name VARCHAR(200) NOT NULL,
    manager_name VARCHAR(200),
    base_location VARCHAR(120),
    office_location VARCHAR(120),
    monday BOOLEAN NOT NULL DEFAULT false,
    tuesday BOOLEAN NOT NULL DEFAULT false,
    wednesday BOOLEAN NOT NULL DEFAULT false,
    thursday BOOLEAN NOT NULL DEFAULT false,
    friday BOOLEAN NOT NULL DEFAULT false,
    leader VARCHAR(200),
    department VARCHAR(200),
    category VARCHAR(200),
    business_unit VARCHAR(200),
    level VARCHAR(200),
    remarks VARCHAR(1000),
    source_sheet VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (roster_version_id, employee_code)
);

CREATE INDEX IF NOT EXISTS roster_employees_code_idx
    ON roster_employees (employee_code);

CREATE INDEX IF NOT EXISTS roster_employees_manager_idx
    ON roster_employees (roster_version_id, manager_name);

-- The original upload, kept so HR can download exactly what was saved.
CREATE TABLE IF NOT EXISTS roster_files (
    roster_version_id UUID PRIMARY KEY REFERENCES roster_versions(roster_version_id) ON DELETE CASCADE,
    content BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
