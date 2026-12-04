CREATE TABLE IF NOT EXISTS reports (
    report_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    label VARCHAR(200) NOT NULL CHECK (btrim(label) <> ''),
    date_from DATE NOT NULL,
    date_to DATE NOT NULL,
    holidays JSONB NOT NULL DEFAULT '[]',
    unmatched_codes INTEGER CHECK (unmatched_codes >= 0),
    swipe_only JSONB NOT NULL DEFAULT '[]',
    rules_version SMALLINT NOT NULL DEFAULT 1,
    view JSONB NOT NULL DEFAULT '{}',
    created_by UUID NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (date_to >= date_from AND date_to - date_from <= 366)
);

CREATE INDEX IF NOT EXISTS reports_created_idx
    ON reports (created_at DESC);

CREATE TABLE IF NOT EXISTS report_employees (
    report_employee_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    report_id UUID NOT NULL REFERENCES reports(report_id) ON DELETE CASCADE,
    employee_code VARCHAR(100) NOT NULL,
    employee_name VARCHAR(200) NOT NULL,
    manager_name VARCHAR(200),
    expected_dates DATE[] NOT NULL DEFAULT '{}',
    missed_dates DATE[] NOT NULL DEFAULT '{}',
    punch_times JSONB,
    reviewed BOOLEAN NOT NULL DEFAULT false,
    review_note VARCHAR(2000) NOT NULL DEFAULT '',
    reviewed_by UUID REFERENCES users(user_id),
    reviewed_at TIMESTAMPTZ,
    office_location VARCHAR(120),
    leader VARCHAR(200),
    department VARCHAR(200),
    category VARCHAR(200),
    business_unit VARCHAR(200),
    level VARCHAR(200),
    remarks VARCHAR(1000),
    remark_category VARCHAR(30),
    remark_keyword VARCHAR(100),
    review_reason VARCHAR(30),
    excused_days JSONB NOT NULL DEFAULT '{}',
    unrostered_dates DATE[] NOT NULL DEFAULT '{}',
    repeat_previous_month BOOLEAN NOT NULL DEFAULT false,
    action_taken VARCHAR(2000),
    action_remarks VARCHAR(2000),
    action_recorded_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (report_id, employee_code)
);

CREATE INDEX IF NOT EXISTS report_employees_manager_idx
    ON report_employees (report_id, manager_name);
