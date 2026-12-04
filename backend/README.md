# Attendance FastAPI backend

Feature-wise MVC backend for the TCG attendance reconciliation portal. It stores the roster, access card punches, holidays, saved reports and HR reviews in PostgreSQL, and computes office-day compliance on the server. The API plan lives in `../plan.md`.

## Setup

```bash
cd backend
cp .env.example .env
```

Fill in the PostgreSQL and JWT values in `.env`. The backend only reads `backend/.env`.

Start the PostgreSQL service. It listens on host port 5433 and creates the `attendance` database, so the PostgreSQL user and password in `.env` must match `services/postgres.yml`:

```bash
docker compose -f services/postgres.yml up -d
```

Install the dependencies manually as required by the project workflow:

```bash
uv sync
playwright install chromium
```

PDF exports are printed by headless Chromium through Playwright, so the browser has to be installed once on every machine. The Docker image installs it during the build.

The files in `database/` hold the full current schema. A fresh database is built by running them in this order: auth, roster, punch, holiday, remark, report, activity. An existing database is brought up to date with the migration files after approval. `002_attendance_schema.sql` creates the roster, punch, holiday, report and activity tables. `003_drop_s3_and_otp.sql` drops the S3 upload tables and the OTP and profile columns on `users`. `004_report_snapshot_punches.sql` stores punch times and the unmatched card count inside each saved report. `005_upload_standardization.sql` adds the optional roster columns and saved upload issues, makes the two location columns nullable, stores card names, and lets a swipe row carry only a date. `006_remarks.sql` creates the remark keywords, seeded from the agreed list, and the HR overrides. `007_exception_workflow.sql` freezes remark, attribute and exception data in saved reports and adds the manager action columns. `008_saved_views_and_upload_files.sql` keeps the on-screen view with each saved report and keeps the original roster and swipe upload files:

```bash
set -a && source .env && set +a
PW=$(python3 -c "import os,urllib.parse as u; print(u.quote(os.environ['POSTGRES_DB_PASSWORD']))")
psql "postgresql://$POSTGRES_DB_USER:$PW@$POSTGRES_DB_HOST:$POSTGRES_DB_PORT/$POSTGRES_DB_NAME" \
  -v ON_ERROR_STOP=1 -f database/migrations/003_drop_s3_and_otp.sql
```

There is no signup, OTP or password reset API. HR admins are only created or reset with the scripts, each password is asked twice and never echoed:

```bash
guvrun scripts/create_admins.py
```

For one account at a time:

```bash
guvrun scripts/create_admin.py --email tcg.hr@example.com --name "tcg hr"
guvrun scripts/create_admin.py --email tcg.hr@example.com --reset-password
```

Start the API:

```bash
guv app.main:app --reload --host 0.0.0.0 --port 8000
```

Swagger is available at `http://localhost:8000/docs` outside production.

## How data gets in

1. Log in with `POST /api/auth/login` and send the bearer token on every other call.
2. Roster files go to `POST /api/roster/preview`, then `POST /api/roster/versions`, as multipart form data with a `file` part and an `effective_from` date.
3. Access card files go to `POST /api/punches/imports/preview`, then `POST /api/punches/imports`, as multipart form data with a `file` part.
4. Holidays are added with `POST /api/holidays`.

Both file types accept xlsx or csv, picked by the file extension. Files above `MAX_IMPORT_BYTES` get a 413. Csv dates use ISO format like `2026-09-03` and `2026-09-03 09:15:00`. Files are parsed in memory and never stored, only their name and hash are saved.

Re-uploading an access-card file checks its actual saved punches, even when its hash already exists. Identical days are skipped, missing days are added, and changed times replace the existing record for the same normalized employee code and date. The preview shows `to_add`, `to_update`, `to_skip`, and before/after values in `conflicts`. Approving saves all changes in one transaction; invalid files save nothing. Days absent from the file are retained, and saved report snapshots keep their original compliance results. Existing file hashes reuse their import id and return 200 with `duplicate: true`; new files return 201. `added`, `updated`, and `skipped` describe this request, and updates are recorded in workspace activity.

## Reports

| Screen | Endpoint |
|---|---|
| Dashboard cards, top and bottom 5, weekly trend | `GET /api/reports/dashboard` |
| Employee attendance table | `GET /api/reports/employees` |
| One person day by day | `GET /api/reports/employees/{employee_code}/days` |
| Manager-wise compliance | `GET /api/reports/managers` |
| Save for review, saved list, mark reviewed | `POST /api/reports`, `GET /api/reports`, `PATCH /api/reports/{report_id}/employees/{employee_code}/review` |
| PDF, Excel or CSV download | `POST /api/reports/export` |
| Roster or access-card upload template | `GET /api/reports/templates?source=roster` or `source=punches` |
| Activity history | `GET /api/activity` |

Report reads take `date_from` and `date_to`, or a saved `report_id`. Without dates they use the last full Monday to Sunday week in `REPORT_TIMEZONE`.

The roster must be saved with an effective date on or before the report start. Match employees by normalized code only. For each scheduled Monday to Friday, excluding holidays, any punch means present; no punch means absent. Other weekdays and unknown codes do not count toward compliance. If the selected week has no imported punches, all expected days are absent, so choose dates covered by the access-card file when checking an import.

A saved report is a full snapshot. Expected and missed dates, holidays, punch times and the unmatched card count are frozen at save time, so later imports never change it. Only HR reviews and notes keep changing. Reports saved before punch times were stored still read punch times live.

Exports follow what the HR user sees. The summary, top and bottom 5, weekly trend and manager table follow the dates and manager. The employee lists also follow the table filters for search, finding, needs attention, reviewed and sort order. PDF is the default and mirrors the dashboard. Excel has one sheet per section, including daily punches for every listed employee. CSV stacks the same sections in one file.

`POST /api/reports/export` and `GET /api/reports/templates` return the file itself, not JSON. The file name comes in the `Content-Disposition` header, which CORS exposes to the browser.

## Tests

Tests run against a separate `attendance_test` database. The suite creates it when missing, rebuilds its schema from the `database/*.sql` files at the start of every run, and rolls back every test. Local runs reuse the PostgreSQL host, port, user and password from `.env`. Everything else comes from `.env.test`. No test reaches an outside service.

```bash
guvtest tests/ --cov
```
