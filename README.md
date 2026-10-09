# TCG Attendance Reconciliation

Single-page React workspace and FastAPI backend for roster versions, access-card imports, holidays, attendance compliance, saved reports, HR reviews, exports, and activity history.

## Run locally

The frontend only needs the backend URL:

```bash
cd frontend
cp .env.example .env
bun install
bun run dev
```

```env
VITE_API_URL=http://127.0.0.1:8000
```

Start the backend separately:

```bash
cd backend
cp .env.example .env
uv sync
guv app.main:app --reload --host 0.0.0.0 --port 8000
```

The backend setup, PostgreSQL service, migration, and HR admin commands are documented in [backend/README.md](backend/README.md). Self-signup is disabled. Create or reset the HR admin with `backend/scripts/create_admin.py`.

## Data flow

1. Sign in through the FastAPI JWT login.
2. Send an xlsx or csv roster file straight to the backend, preview it, then approve the effective-dated version.
3. Upload access-card data, review conflicts and unmatched codes, then approve the import.
4. Generate live reports for a date range or open a saved snapshot.
5. Save a report before marking employee findings reviewed.

Spreadsheet parsing, matching, reporting rules, ranking, filters, and pagination run in the backend. The browser does not calculate attendance or connect to PostgreSQL directly.

## Frontend

The React application lives in `frontend/` and uses TypeScript, Vite, Tailwind CSS 4, Redux Toolkit, Redux Persist, React Router, Axios, Radix primitives, Lucide, Sonner, and next-themes. Bun manages frontend dependencies and commands.

The workspace sections and their typed API clients live together in `frontend/src/components/<feature>/`. Shared UI components cover filters, tables, dialogs, pagination, loading, and errors. `frontend/src/components/Router.tsx` defines routes, and `frontend/src/redux/axios.ts` configures the single HTTP client.

After sign-in, all features live on one page at `/`. Header links scroll to overview, employee attendance, source records, holidays, and activity. Details, reviews, direct spreadsheet imports, saved history, and file exports open in dialogs. Profile, password recovery, and S3 file management have been removed to match the active backend. See [frontend/API_COVERAGE.md](frontend/API_COVERAGE.md) for the current endpoint mapping and [frontend/README.md](frontend/README.md) for architecture and contract regeneration.

The admin session persists in local storage. A 401 response clears it, and session changes sync across tabs. Logout revokes the token through the backend. Never expose database or JWT credentials through a `VITE_` variable.

## Check

```bash
cd frontend
bun run build
```

Backend checks:

```bash
cd backend
guvtest tests/
```
