# Attendance frontend

A single-page HR workspace built with React, TypeScript, Vite, Tailwind CSS, Redux, Axios, and Radix dialogs. The design uses a muted lavender palette, compact report controls, and responsive attendance tables.

```bash
bun install --frozen-lockfile
bun run dev
bun run build
```

Set `API_URL` in `.env` using `.env.example`. The backend must allow the frontend origin through CORS, including `Content-Disposition` for export filenames. Static hosting needs a fallback to `index.html`.

## One workspace

After sign-in, everything lives at `/`. Header navigation scrolls to sections on that page. Employee details open in a side drawer. Imports, exports, manager packs, remark decisions and saved report history open in dialogs. There are no separate feature pages, profile page, or file manager.

- **Non-compliance:** The landing view. Dates, saved reports, Manager, Leader, Department, Category, BU, Level and Office filters, one KPI strip, a dense sortable table with exception tags, and two small charts, compliance by manager and a weekly or monthly trend.
- **HR review:** Remarks the system could not read, every remark and how it was read, HR decisions, the keyword list, and data errors from roster uploads.
- **Source records:** Employee schedules, effective roster versions, manager directory, access-card records, import history, unmatched codes, and team compliance.
- **Holiday calendar:** Add and remove office holidays. New reports reflect changes; snapshots retain their original data.
- **Workspace activity:** Filtered history of imports, reports, reviews, exports, remark changes, manager packs, and holiday changes.

The monthly flow runs top to bottom: upload the roster and swipes, settle remarks in HR review, save the period, download the manager packs, then upload the filled packs to close open items.

Roster and access-card imports use direct multipart requests. Choose a spreadsheet in a dialog, preview the returned data and issues, and explicitly approve it before records are saved. No S3 upload IDs are required. Excel and CSV exports download directly from the backend.

Sign-in uses the backend's OAuth2 form login. Session expiration returns to sign-in. Logout revokes the session on the server. Password recovery and editable profiles are absent because the backend no longer exposes them.

## Architecture

`src/components/Router.tsx` lazily loads sign-in and the workspace shell. `Dashboard.tsx` composes the sections. API clients remain next to their feature components and share the Axios instance in `src/redux/axios.ts`.

Only auth and app preferences persist. Applied report and list filters are stored in the URL. Counts, ranking, attendance, and pagination come from the backend. The interface supports dark mode, keyboard navigation, reduced motion, and loading, error, and empty states.

## Refresh the API contract

From `backend/`, export the registered app contract without connecting to the database:

```bash
guvrun -c 'import json; from pathlib import Path; from app.main import app; Path("../frontend/api-contract.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")'
```

Then from `frontend/`:

```bash
bun run api:generate
bun run build
```

The generated request, response, and filter types reflect the active backend.

## Validation

`bun run build` checks TypeScript and builds production assets. `bun run format` formats source files. Browser checks can use OpenAPI example fixtures to inspect layouts and interactions without touching real records. No frontend test suite is included.
