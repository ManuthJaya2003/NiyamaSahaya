# NiyamaSahaya

NiyamaSahaya helps workers prepare labour complaints and routes submitted cases to an officer. Automated results use approved, clause-cited rules only; cases that cannot be checked are sent for officer review.

## Run locally

1. Copy `.env.example` to `.env`. Add a server-side `GEMINI_API_KEY` only if you want payslip extraction and Live voice; the API starts without it.
2. Install the API dependencies and run FastAPI from the repository root:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r api\requirements.txt
   uvicorn app.main:app --app-dir api --reload
   ```

3. In another terminal, install and run the web app:

   ```powershell
   npm --prefix web install
   npm --prefix web run dev
   ```

   Open `http://localhost:5173`. Vite proxies `/api` requests to FastAPI on port 8000.

The default SQLite database is `data/niyamasahaya.sqlite3`; set `DATABASE_PATH` to change it. The web app can be installed as a PWA. Offline mode caches the app shell only; submitting cases and loading the officer queue require a connection.

## API

- `GET /api/health`
- `GET /api/rules/{pack}` — returns approved rules only.
- `POST /api/sessions`, `POST /api/sessions/{id}/answers`, `POST /api/sessions/{id}/documents`, `POST /api/sessions/{id}/submit`
- `POST /api/live-token` — creates a short-lived, single-use Live API token; the permanent API key stays on the server.
- `GET /api/cases`, `PATCH /api/cases/{id}` — officer queue and audited actions.

Payslip images are processed in memory and are not written to disk. Extracted fields are not used in calculations until the worker confirms them. Do not enter real names, NIC numbers, phone numbers, or other identifying details. Use synthetic data for demonstrations.

## Checks

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\ruff.exe check api
npm --prefix web test
npm --prefix web run build
```
