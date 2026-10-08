# Attendance workspace

Vue 3 + TypeScript + Vite, managed with Bun.

```sh
bun install
bun run dev
bun run build
```

Internal TCG Attendance Reconciliation portal. The dashboard requires sign-in and approved HR membership before showing uploads. It reuses a saved roster, accepts recurring access-card files, and calculates office-day compliance for a selected period. Vue, Bun, and Supabase remain the stack; no separate backend or D365 integration.

## Supabase setup

Keep `.env` private; it is ignored by Git. Add `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` using `.env.example` as a guide. The database connection string stays server-only. Restart Vite after changing environment variables.

Run `bun run db:migrate` to install the migrations under `supabase/migrations`. Existing schema stages are skipped; explicit attendance privileges are reapplied. It creates attendance tables without changing other application tables. Alternatively, run the SQL files in order in Supabase's SQL editor. The app does not need a database connection string for normal reads/writes; it uses the project URL, publishable key, user session, and access policies.

Migration `004_compliance_rules.sql` adds audited holiday settings, nullable punch times, and normalized employee-code uniqueness. Install it before using the updated imports/dashboard. It does not rewrite historical records. If legacy employee/date rows collide after trimming and uppercasing codes, the migration rolls back instead of merging evidence; resolve those collisions explicitly before retrying.

Create an HR user in Supabase Authentication, then add that user's UUID to the allowlist in the SQL editor:

```sql
insert into public.attendance_members (user_id) values ('APPROVED-HR-USER-UUID');
```

Alternatively, provision and approve a new HR user with the local script. It prompts for any missing email, password, and Supabase secret key. Password and key input stay hidden:

```sh
bun run hr:create
```

The script creates an email-confirmed Supabase Auth user and adds its UUID to `attendance_members`. `SUPABASE_SECRET_KEY` in `.env` is optional when the key is entered at the prompt, and the legacy `SUPABASE_SERVICE_ROLE_KEY` is also supported. Never prefix either key with `VITE_` or expose it in frontend code.

The app uses email/password login for provisioned users. Only allowlisted users can access saved attendance records. Audit events are written by database triggers; the frontend cannot edit them.

1. Sign in with an approved HR account.
2. Preview and approve the roster with an effective date. Upload it once; subsequent updates create versions. The latest version for each effective date applies to reports. A full roster replaces the prior roster from that date, including removed employees.
3. Preview access-card data daily, weekly, or monthly, then approve the import. The roster does not need to be reuploaded.
4. Choose a reporting period and generate a report from saved data. Save the report to enable HR reviews. Saved reports retain their original evidence and reviews even when new data arrives; generate a new report to use updated data.

| Upload case | Result |
| --- | --- |
| Exact same access-card file | SHA-256 fingerprint detects it; no records added |
| Different file containing identical employee/date punches | Existing rows skipped |
| File containing old and new dates | Identical rows skipped, new rows inserted |
| Existing employee/date with different punch times | Entire import blocked; old and incoming values displayed |
| Identical duplicate rows within one file | Collapsed before import |
| Multiple punch rows for the same employee/date within one file | Combined into one day using the earliest/latest observed timestamps |
| Same roster file and effective date | Skipped |
| Updated roster | Creates a version; earlier roster history remains |

Conflicting punch corrections are not automatically merged or overwritten. An explicit audited correction workflow can be added when HR defines its approval rules. Database functions perform atomic imports and recheck conflicts, including concurrent uploads. Import attempts and outcomes are logged in the database.

Duplicate roster codes must be resolved in the source file before saving. Card numbers and access-card employee names are not persisted.

Punch records are keyed by employee code/date. Codes are trimmed and uppercased without removing leading zeros or internal characters; access-card names are never used to match employees. First/end punch times can be null, but at least one valid punch is required. Unknown codes can be retained for import hygiene, but never contribute to expected/present/absent counts. Preview lists unknown codes against the roster effective on each attendance date.

Roster versions and saved reports use JSON snapshots; reviews and audit events are relational. Schedule changes within a period use effective-dated roster history. New reports also snapshot the holiday dates/descriptions and calculation rules version. Holidays added/removed later do not alter an open or saved report; generate a new report to use updated settings. Legacy saved reports retain exact-code matching and show a regeneration notice.

## Attendance rules and dashboard

- Match on normalized employee code only. Count Monday–Friday dates marked Yes in the effective roster; skip blank weekdays, weekends, and holidays.
- Any valid punch on an expected date means present, with no minimum hours. Multiple punches count once. Zero-punch roster employees remain absent on every expected day.
- Employee compliance = present expected days / expected days × 100. Overall compliance uses total present / total expected, not an average of employee percentages.
- Zero expected days means Not applicable, not 0% or 100%; those employees are excluded from ranking.
- Top/bottom lists show up to five employees. Equal ratios share a competition rank (1, 1, 3); employee code orders ties. Ranking uses unrounded ratios; display rounds to one decimal place.
- The default period is the last completed Monday–Sunday in Asia/Kolkata. It loads automatically when roster coverage and holiday settings are available. Last week resets the range and regenerates the report.
- The dashboard shows overall compliance, expected/present/absent totals, a labelled attendance-split bar, employee rankings, missed dates, and an all-expected-days-absent highlight.

Individual leave is deliberately excluded per the developer brief. An absent/non-compliant finding means no observed punch on an expected day; HR review does not turn it into present or imply an approved absence.

Remaining v1 work: CSV import; week/month employee calendar; CSV/Excel export; weekly trend chart; theme switch; explicit session timeout/username-login decision; final TCG logo/colours and Northstar deployment configuration. Current Supabase login is provisioned email/password with no signup screen; disable public signup in the Supabase project as well.

`bun run test` runs Vitest unit and Vue component tests; `bun run test:watch` watches for changes. Tests cover login/member upload gates, Excel dates, single/multiple punches, normalized codes, overlapping imports, effective-dated roster changes, holiday snapshots, weighted compliance, rankings, last-week defaults, and unavailable holiday settings. Unit/component tests mock Supabase and do not write to the database. `bun run db:check` is a separate opt-in live Supabase check: it verifies transactional imports, conflicts, holiday audit, and access policies using synthetic data rolled back after the checks (identity sequences may advance).

## Vue basics for a React developer

The UI uses attendance-workbook tabs, a responsive employee register, and locally bundled IBM Plex Sans. Employee rows default to 10 per page, with 25/50-row options. Search and attention filters reset pagination. Changing the selected dates disables review until the correct report is generated or reopened. Roster approval previews additions, changes, and removals; new reports include only employees active within the period. Stored roster history and reviews are fetched in pages to avoid Supabase's default response limit.

Read `src/App.vue`. `<script setup lang="ts">` holds component logic; `<template>` holds markup. Global styles live in `src/style.css`.

| React | Vue |
| --- | --- |
| `useState('')` | `const search = ref('')` |
| State setter | Assign `search.value` in script |
| Derived value / `useMemo` | `computed(() => ...)` tracks reactive dependencies |
| Controlled input + `onChange` | `v-model="search"` binds input and state |
| `{value}` | `{{ value }}`; refs unwrap in templates |
| `rows.map(...)` + `key` | `v-for="employee in visible" :key="employee.code"` |
| Conditional rendering | `v-if="!visible.length"` |
| `onClick` | `@click` |
| Dynamic attribute | `:disabled="busy"` |

Setup runs once per component instance. Vue tracks reactive reads and updates rendered output when state changes; it does not rerun the whole setup script on each update.

Refs need `.value` in TypeScript but not in templates. Objects inside a normal `ref` are deeply reactive. Replacing `reviews.value` after a database read updates the table and `reviewedCount`.

Child components use `defineProps` for inputs and `defineEmits` for events. Use `onMounted` for mount work, `watch` for side effects, and `computed` for derived values.

Try filtering by code, toggling missing-punch findings, then marking a record reviewed. Trace each change to its ref, computed value, and template binding.

`src/attendance.ts` contains pure attendance rules. `src/supabase.ts` creates the API client. `onMounted` restores the session; async handlers import, save, and review data. `busy` and `message` refs drive loading and error feedback. Never put service-role credentials in the browser.
