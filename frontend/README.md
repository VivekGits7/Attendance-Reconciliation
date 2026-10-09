# Attendance frontend

React 19 and TypeScript with Vite, Tailwind CSS 4, Redux Toolkit and Redux Persist, React Router 7, Radix dialogs and tabs, Axios, Lucide, Sonner, next-themes, and Motion. Use Bun for dependencies and scripts.

```bash
bun install --frozen-lockfile
bun run dev
bun run build
```

Set `VITE_API_URL` in `.env` using `.env.example`. The backend and S3 bucket must allow the frontend origin through CORS. Static hosting needs an SPA fallback to `index.html` for React Router paths.

## Workspace sections

| Section | Features |
| --- | --- |
| Overview | Live or saved period, manager scope, summary, rankings, weekly trend, data notes, save and export |
| Attendance reports | Employee findings, daily attendance, saved HR reviews, manager compliance, snapshots |
| Employee roster | Employees, effective-dated versions, manager directory, upload, preview, approve |
| Access-card records | Punches, import history, unmatched codes, upload, conflicts, preview, approve |
| Holidays | Complete listing filters, add and delete |
| Activity | Action, entity, report, employee and date filters, complete event details |
| Files | Upload categories, upload progress, completion, downloads, deletion, existing file management |
| Profile & service | All editable profile fields, complete account information, service version and health |
| Sign in | OAuth2 form login, email OTP recovery, password reset, server logout |

## Architecture

- `src/components/Router.tsx` is the route source of truth. Pages load lazily under `src/layouts/Layout.tsx`.
- Feature folders colocate pages and API clients. HTTP calls live in the API files rather than page components.
- `src/redux/axios.ts` is the single Axios instance. It adds the bearer token to backend calls and signs out expired sessions. Direct S3 uploads send the returned form fields without auth headers.
- Only `auth` and `app` Redux slices persist. Upload records belong to the current session and clear on logout. Cross-tab session changes sync through storage events.
- `src/types/api.ts` contains generated OpenAPI request, response, path and query types. `src/types/contract.ts` contains generated filter metadata. Filter controls include every query parameter with the backend enum choices and constraints.
- URL parameters store applied filters and the selected section. Lists use backend totals, limits and offsets. Record details expose all returned fields, including nested changes, warnings, missed dates and audit details.
- Shared Radix dialogs and tabs support keyboard navigation and focus management. Pages support light/dark themes, mobile navigation, reduced motion, and loading/error/empty states.

## Refresh the API contract

From `backend/`, export the registered app contract without connecting to the database:

```bash
guvrun -c 'import json; from pathlib import Path; from app.main import app; Path("../frontend/api-contract.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")'
```

Then run from `frontend/`:

```bash
bun run api:generate
bun run build
```

The backend contract is the source of truth. Regenerate it whenever endpoint fields or filters change and update the corresponding feature workflow if a new endpoint is introduced. [API_COVERAGE.md](API_COVERAGE.md) maps the current 35 endpoints and all query parameters to their UI sections.

## Validation

`bun run build` checks TypeScript and generates the production bundle. `bun run format` formats source files. No frontend test suite is included, as requested. Backend tests stay under `backend/tests/`.

The browser never calculates attendance or connects directly to PostgreSQL. Report snapshots preserve their original data; reviews need a saved report ID. Manager autocomplete searches partial names, then applies the selected full manager name. Dates default to the last complete Monday–Sunday week for reports.
