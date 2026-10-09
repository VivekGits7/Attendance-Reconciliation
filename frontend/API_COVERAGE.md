# Frontend API coverage

All attendance features live on one page at `/`. Sign-in is the only separate route. Dialogs handle employee details, reviews, saved report history, imports, and exports.

| Method | Endpoint | UI |
| --- | --- | --- |
| POST | `/api/auth/login` | Sign-in or header sign-out |
| POST | `/api/auth/logout` | Sign-in or header sign-out |
| POST | `/api/roster/preview` | Source records, roster or preview-and-approve dialog |
| POST | `/api/roster/versions` | Source records, roster or preview-and-approve dialog |
| GET | `/api/roster/versions` | Source records, roster or preview-and-approve dialog |
| GET | `/api/roster/employees` | Source records, roster or preview-and-approve dialog |
| GET | `/api/roster/managers` | Source records, roster or preview-and-approve dialog |
| POST | `/api/punches/imports/preview` | Source records, card records or preview-and-approve dialog |
| POST | `/api/punches/imports` | Source records, card records or preview-and-approve dialog |
| GET | `/api/punches/imports` | Source records, card records or preview-and-approve dialog |
| GET | `/api/punches` | Source records, card records or preview-and-approve dialog |
| GET | `/api/punches/unmatched` | Source records, card records or preview-and-approve dialog |
| GET | `/api/holidays` | Holiday calendar |
| POST | `/api/holidays` | Holiday calendar |
| DELETE | `/api/holidays/{holiday_id}` | Holiday calendar |
| GET | `/api/reports/dashboard` | Overview |
| GET | `/api/reports/employees` | Employee attendance |
| GET | `/api/reports/employees/{employee_code}/days` | Employee attendance dialog |
| GET | `/api/reports/managers` | Manager filter dropdowns for saved reports |
| POST | `/api/reports` | Report controls and saved report history |
| GET | `/api/reports` | Report controls and saved report history |
| PATCH | `/api/reports/{report_id}/employees/{employee_code}/review` | Employee attendance dialog |
| POST | `/api/reports/export` | Export report dialog, PDF, Excel or CSV direct file download with the table filters |
| GET | `/api/reports/templates` | Source records upload boxes and import dialog, direct file download |
| GET | `/api/activity` | Workspace activity |
| GET | `/` | Backend monitoring, no user-facing settings section |
| GET | `/health` | Backend monitoring, no user-facing settings section |

Request and response types are regenerated from the active FastAPI app. Removed profile, recovery, and S3 upload endpoints are absent from the contract and UI.

List filters use backend query metadata, enums, constraints, totals, limits, and offsets. Employee attendance uses the shared reporting period and manager plus its own search, finding, attention, reviewed, sorting, and pagination controls. Other source lists expose the complete filter set under Filters & sorting.

Roster preview and save send multipart `file` and `effective_from`. Card preview and import send multipart `file`. Preview failures keep approval disabled. The source data changes only after approval.

Saved reports accept reporting dates and an optional label. Saving selects the snapshot immediately so HR can add or undo reviews and edit notes. Export uses the selected live period or snapshot, reporting manager, attention-only setting, and Excel or CSV format. Binary responses use Content-Disposition for the downloaded filename and parse JSON error blobs when requests fail.
