CREATE TABLE IF NOT EXISTS remark_keywords (
    remark_keyword_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    keyword VARCHAR(100) NOT NULL CHECK (btrim(keyword) <> ''),
    category VARCHAR(30) NOT NULL
        CHECK (category IN ('leave', 'remote', 'onsite', 'notice_period', 'other', 'flag_only')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE UNIQUE INDEX IF NOT EXISTS remark_keywords_keyword_unique
    ON remark_keywords (lower(keyword));

INSERT INTO remark_keywords (keyword, category)
VALUES
    ('leave', 'leave'),
    ('PL', 'leave'),
    ('CL', 'leave'),
    ('SL', 'leave'),
    ('vacation', 'leave'),
    ('off', 'leave'),
    ('remote', 'remote'),
    ('WFH', 'remote'),
    ('work from home', 'remote'),
    ('working from', 'remote'),
    ('outside Kolkata', 'remote'),
    ('onsite', 'onsite'),
    ('on site', 'onsite'),
    ('deployed', 'onsite'),
    ('client site', 'onsite'),
    ('notice period', 'notice_period'),
    ('SNP', 'notice_period'),
    ('serving notice', 'notice_period'),
    ('last working day', 'notice_period'),
    ('US timezone', 'other'),
    ('sabbatical', 'other'),
    ('maternity', 'other'),
    ('long leave', 'other'),
    ('in office', 'flag_only'),
    ('from office', 'flag_only'),
    ('days per month', 'flag_only'),
    ('will get approval', 'flag_only'),
    ('approval from', 'flag_only')
ON CONFLICT ((lower(keyword))) DO NOTHING;

CREATE TABLE IF NOT EXISTS remark_overrides (
    remark_override_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    roster_month DATE NOT NULL CHECK (EXTRACT(DAY FROM roster_month) = 1),
    employee_code VARCHAR(100) NOT NULL,
    remark_text VARCHAR(1000) NOT NULL,
    category VARCHAR(30) NOT NULL
        CHECK (category IN ('leave', 'remote', 'onsite', 'notice_period', 'other', 'not_excused')),
    excused_dates DATE[],
    overridden_by UUID NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (roster_month, employee_code)
);
