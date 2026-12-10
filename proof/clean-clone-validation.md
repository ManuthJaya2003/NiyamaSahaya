# Clean-clone validation

Validation date: 2026-12-10

Source commit: `8bcfe4c0aa82c0aed24eaaf999e37cae1f7bb516`

The checks below were run from a fresh local clone of the source commit with a new
Python virtual environment and frontend dependencies installed from the lockfile.

## Environment

- Python: 3.13.17
- Node.js: 26.13.1
- npm: 11.6.3
- No repository `.env` file was copied into the clone.

## Commands and results

| Command | Result |
| --- | --- |
| `python -m venv .venv` | Passed |
| `.\.venv\Scripts\python.exe -m pip install -r api\requirements.txt` | Passed |
| `npm ci --prefix web` | Passed; 0 vulnerabilities reported |
| `.\.venv\Scripts\python.exe -m pytest api\tests` | Passed; 170 tests |
| `.\.venv\Scripts\ruff.exe check api` | Passed |
| `npm test --prefix web` | Passed; 27 tests |
| `npm run build --prefix web` | Passed; TypeScript check and Vite production build |
| `.\.venv\Scripts\python.exe eval\run_demo_eval.py` | Passed; 30/30 synthetic demo cases and 174 checks |

Pytest emitted one Starlette deprecation warning about using `httpx` with
`starlette.testclient`.

## Scope and limitations

These checks establish that the committed prototype can be installed and its
automated checks pass from a fresh clone in the environment above. The demo
evaluation only checks consistency with explicitly unverified demo rules; it is
not legal validation or a measure of real-world accuracy. API tests include
synthetic integration coverage for the reviewed labour pack, but do not
independently validate its legal accuracy. This run does not verify Gemini
features, production deployment, or the CI Python 3.11 / Node 20 runtime
combination.
