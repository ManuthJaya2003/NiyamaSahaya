# NiyamaSahaya

NiyamaSahaya is a demonstration prototype that helps workers prepare a labour complaint and routes submitted cases to an officer. It is not an official government service and does not provide legal advice. Use synthetic information only.

## Demo video

Watch the [NiyamaSahaya demo on YouTube](https://youtu.be/nPoPwvOkIk0) (about 2 minutes): worker intake in English, Sinhala, and Tamil; Gemini payslip extraction with worker confirmation; the deterministic result with rule citations; and the officer desk with masked contacts, reasoned actions, and an audit trail, plus voice input via live speech or a recorded clip.

## Architecture

```text
Worker / officer browser (React + Vite PWA)
                  |
          /api requests
                  v
       FastAPI routes and schemas
          |                 |
  answer validation     SQLite store
          |
  rule engine and triage ---- rule packs
          |
  case result and officer queue
```

- `web/src/citizen` contains worker intake, payslip review, and voice UI; `web/src/officer` contains the officer queue and case actions.
- `api/app/routes.py` validates requests and coordinates sessions, document extraction, triage, and officer actions. `api/app/schemas` defines the API data models.
- `api/app/engine` validates answers and evaluates rules, calculates amounts, and assigns priority. `api/app/agents/triage.py` runs those deterministic steps and can use Gemini for issue classification when needed and for wording explanations. Model output does not determine the verdict, amount, or priority.
- `api/app/store/sqlite.py` persists sessions and cases in SQLite. The default database is `data/niyamasahaya.sqlite3`; set `DATABASE_PATH` to use another location.
- `api/app/privacy` masks Sri Lankan NIC and phone patterns in free-text answers, officer queue responses, and formatted logs. This masking does not remove personal information from uploaded images or audio sent to an online service; never use real personal data.

### Rules and demo mode

With demo mode off, the loader reads reviewed rules from `rules/packs`. Draft rules are not used for decisions. The labour pack records Member 3's review; see [the source and review notes](rules/sources/README.md). This project review is not an official government or independent legal certification.

Demo rules are disabled by default. To use the explicitly unverified rules in `rules/demo` instead of the reviewed pack, set `DEMO_RULES=1` in `.env` and restart the API. Demo results and citations are not law and must never be used to assess a real complaint. Leave this setting at `0` to use the reviewed pack.

### Important demo limitations

- The officer PIN (`1234`) is a client-side demonstration gate, not authentication. Do not expose this build as a production service or use it for real cases.
- Gemini-powered payslip extraction and Live voice require a server-side `GEMINI_API_KEY` and an internet connection. Do not put that key in frontend code or commit it.
- The PWA caches the application shell only. Submitting cases and loading the officer queue require a connection.

## Run locally

1. Copy `.env.example` to `.env`. Keep `DEMO_RULES=0`. Add a server-side `GEMINI_API_KEY` only if you want to try payslip extraction or Live voice.
2. From the repository root, install API dependencies and start FastAPI:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install -r api\requirements.txt
   uvicorn app.main:app --app-dir api --reload
   ```

3. In a second terminal, install frontend dependencies and start Vite:

   ```powershell
   npm ci --prefix web
   npm --prefix web run dev
   ```

   Open `http://localhost:5173`. Vite proxies `/api` requests to FastAPI on port 8000. The API health check is `http://localhost:8000/api/health`.

## API overview

- `GET /api/health`
- `GET /api/rules/{pack}`
- `POST /api/sessions`
- `POST /api/sessions/{id}/answers`
- `POST /api/sessions/{id}/documents`
- `POST /api/sessions/{id}/submit`
- `POST /api/live-token` — creates a short-lived Live API token; the permanent API key stays on the server.
- `GET /api/cases`
- `PATCH /api/cases/{id}` — officer actions are recorded with their reasons.

Payslip images are processed in memory and are not written to disk. Extracted fields are not used in calculations until the worker confirms them. Use only invented names, NICs, phone numbers, payslips, and complaint details.

## Checks

Run these from the repository root after installing dependencies:

```powershell
.venv\Scripts\python.exe -m pytest api\tests
.venv\Scripts\ruff.exe check api
npm --prefix web test
npm --prefix web run build
python eval\run_demo_eval.py
```

The demo evaluation command checks 30 synthetic examples against unverified demo rules; it is not legal validation or an accuracy measure.

For a clean-clone check, clone the branch into a new directory and follow **Run locally** and **Checks** above. The repository CI also runs API tests, Ruff, frontend tests, TypeScript checking, and a production build on pull requests and pushes to `main`.
