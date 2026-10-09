CREATE TABLE IF NOT EXISTS roster_versions (
    roster_version_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    effective_from DATE NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_hash CHAR(64) NOT NULL,
    employee_count INTEGER NOT NULL CHECK (employee_count BETWEEN 1 AND 20000),
    manager_count INTEGER NOT NULL DEFAULT 0,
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
    base_location VARCHAR(120) NOT NULL DEFAULT '',
    office_location VARCHAR(120) NOT NULL DEFAULT '',
    monday BOOLEAN NOT NULL DEFAULT false,
    tuesday BOOLEAN NOT NULL DEFAULT false,
    wednesday BOOLEAN NOT NULL DEFAULT false,
    thursday BOOLEAN NOT NULL DEFAULT false,
    friday BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (roster_version_id, employee_code)
);

CREATE INDEX IF NOT EXISTS roster_employees_code_idx
    ON roster_employees (employee_code);

CREATE INDEX IF NOT EXISTS roster_employees_manager_idx
    ON roster_employees (roster_version_id, manager_name);
