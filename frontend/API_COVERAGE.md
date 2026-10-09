# Frontend API coverage

The React frontend uses generated request and response types from the active FastAPI OpenAPI contract. Every query parameter is represented in the corresponding filter panel, including sorting, page size and offset. Record details display all fields and nested data without reducing the backend response.

| Method | Endpoint | Section | Query filters |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | Sign in, password recovery, profile | — |
| POST | `/api/auth/logout` | Sign in, password recovery, profile | — |
| POST | `/api/auth/send-otp` | Sign in, password recovery, profile | — |
| POST | `/api/auth/verify-otp` | Sign in, password recovery, profile | — |
| POST | `/api/auth/set-password` | Sign in, password recovery, profile | — |
| GET | `/api/auth/profile` | Sign in, password recovery, profile | — |
| PUT | `/api/auth/profile` | Sign in, password recovery, profile | — |
| GET | `/api/uploads/presigned-url` | Files and guided imports | `file_name`, `file_type`, `folder` |
| POST | `/api/uploads/{file_upload_id}/complete` | Files and guided imports | — |
| GET | `/api/uploads/{file_upload_id}/download-url` | Files and guided imports | — |
| DELETE | `/api/uploads/{file_upload_id}` | Files and guided imports | — |
| POST | `/api/roster/preview` | Employee roster | — |
| POST | `/api/roster/versions` | Employee roster | — |
| GET | `/api/roster/versions` | Employee roster | `date_from`, `date_to`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/roster/employees` | Employee roster | `as_of`, `roster_version_id`, `search`, `manager_name`, `office_day`, `not_scheduled`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/roster/managers` | Employee roster | `as_of`, `date_from`, `date_to`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| POST | `/api/punches/imports/preview` | Access-card records | — |
| POST | `/api/punches/imports` | Access-card records | — |
| GET | `/api/punches/imports` | Access-card records | `date_from`, `date_to`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/punches` | Access-card records | `employee_code`, `date_from`, `date_to`, `punch_import_id`, `unmatched_only`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/punches/unmatched` | Access-card records | `date_from`, `date_to`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/holidays` | Holidays | `year`, `date_from`, `date_to`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| POST | `/api/holidays` | Holidays | — |
| DELETE | `/api/holidays/{holiday_id}` | Holidays | — |
| GET | `/api/reports/dashboard` | Overview | `date_from`, `date_to`, `report_id`, `manager_name` |
| GET | `/api/reports/employees` | Attendance reports | `date_from`, `date_to`, `report_id`, `manager_name`, `search`, `finding`, `needs_attention`, `reviewed`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/api/reports/employees/{employee_code}/days` | Attendance reports | `date_from`, `date_to`, `report_id` |
| GET | `/api/reports/managers` | Attendance reports | `date_from`, `date_to`, `report_id`, `manager_name`, `search`, `sort_by`, `sort_order`, `limit`, `offset` |
| POST | `/api/reports` | Attendance reports | — |
| GET | `/api/reports` | Attendance reports | `search`, `date_from`, `date_to`, `sort_by`, `sort_order`, `limit`, `offset` |
| PATCH | `/api/reports/{report_id}/employees/{employee_code}/review` | Attendance reports | — |
| POST | `/api/reports/export` | Attendance reports | — |
| GET | `/api/activity` | Activity | `action`, `entity_type`, `report_id`, `employee_code`, `date_from`, `date_to`, `sort_by`, `sort_order`, `limit`, `offset` |
| GET | `/` | Profile & service | — |
| GET | `/health` | Profile & service | — |

All mutation bodies are typed against their OpenAPI schemas. Login submits the OAuth2 username and password form. Optional OAuth2 transport fields use backend defaults. Password recovery includes email, verification code, and the new password. Profile updates include full name, phone, and avatar URL, with nullable fields cleared explicitly.

Roster previews and saves use the uploaded file ID and effective date. Punch previews and imports use the uploaded file ID. Preview results include blocking errors, warnings, conflicts, duplicates, unmatched codes, changes, and parsed employees. Approval only becomes available when the backend permits it.

Saved reports accept both dates and an optional label. Exports accept both dates, a saved report ID, a manager, the attention-only flag, and Excel or CSV format. Reviews support reviewed state and note replacement, preservation by omission, or clearing with an empty string. The daily attendance dialog exposes its own complete date and snapshot scope.

Manager lookup uses partial `search` on the roster manager directory or on saved-report managers. Selecting a suggestion sends the complete name to the backend’s exact `manager_name` filter. The manager directory and manager compliance sections provide paginated listings beyond the autocomplete suggestions.

File uploads send every returned presigned form field, followed by the file, without a bearer token on the S3 request. Completion verifies the object before it can be imported. Existing file IDs can be completed, downloaded, or deleted. There is no backend upload listing endpoint, so the Files section labels its in-memory list as files from this session.

Pagination and attendance calculations remain server-side. Filters are stored in the URL and can be shared or restored after a refresh. Saved snapshots override live date ranges. HR reviews only apply to saved snapshots.
