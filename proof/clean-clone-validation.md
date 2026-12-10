# Clean-clone validation

Validation date: 2026-12-10

Source commit: `4c84e660c0ec0cac876fb5ca5eb44201f88f04eb`

The checks below were run from a fresh local clone of the source commit with a new
Python virtual environment and frontend dependencies installed from the lockfile.
No repository `.env` file was copied into the clone and `GEMINI_API_KEY` was left
unset, so the run exercises the keyless paths a reviewer or CI would hit.

## Environment

- Python: 3.13.17
- Node.js: 26.13.1
- npm: 11.6.3
- No repository `.env` file; `GEMINI_API_KEY` unset.

## Commands and results

| Command | Result |
| --- | --- |
| `python -m venv .venv` | Passed |
| `.\.venv\Scripts\python.exe -m pip install -r api\requirements.txt` | Passed |
| `npm ci --prefix web` | Passed; 139 packages, 0 vulnerabilities |
| `.\.venv\Scripts\python.exe -m ruff check api` | Passed |
| `.\.venv\Scripts\python.exe -m pytest api\tests` | Passed; 197 tests |
| `npm test --prefix web` | Passed; 29 tests |
| `npx tsc --noEmit` (in `web`) | Passed |
| `npm run build --prefix web` | Passed; TypeScript check and Vite production build |
| `.\.venv\Scripts\python.exe eval\run_demo_eval.py` | Passed; 30/30 cases and 204 checks |

Pytest emitted one Starlette deprecation warning about using `httpx` with
`starlette.testclient`.

## Demo evaluation measures

The evaluation reports the seven measures the project plan asks for. These are the
values produced by the run above.

| Measure | Value | What was counted |
| --- | --- | --- |
| Verdict accuracy | 1.0 | 30 of 30 cases matched `expected.verdict` |
| Clause accuracy | 1.0 | 30 of 30 cases matched `expected.clause` read from the produced citations |
| Issue accuracy | 1.0 | 30 of 30 complaints classified correctly by the deterministic keyword baseline in `eval/classifier.py` (no API key available offline) |
| Desk accuracy | 1.0 | 30 of 30 cases matched `expected.desk` |
| Payslip field accuracy | 1.0 | 46 of 46 engine-consumed fields matched the confirmed evidence, over 29 cases with a confirmed payslip |
| Voice facts captured | 1.0 | 83 of 83 whitelisted facts accepted by `record_answer`; 90 of 90 non-whitelisted intrusions (`nic`, `phone`, `name`) rejected |
| Minutes per case | 0.000003 | Mean triage time per case; median 0.000002, total 0.00008 |

The results file written by that run is committed as `eval/results.json`.

## Continuous integration

GitHub Actions run 45 for this same commit (Python 3.11 / Node 20) completed with
conclusion `success`: `ruff check api`, `pytest`, `npm test`, `npx tsc --noEmit`,
`npm run build` and the gitleaks secret scan.

## Scope and limitations

These checks establish that the committed prototype can be installed and its
automated checks pass from a fresh clone in the environment above. The demo
evaluation only checks consistency with explicitly unverified demo rules; it is
not legal validation or a measure of real-world accuracy. API tests include
synthetic integration coverage for the reviewed labour pack, but do not
independently validate its legal accuracy.

Gemini-dependent behaviour is not exercised here: without an API key the payslip
extraction, live voice token, recorded-clip transcription and model-backed
classify/explain steps either return a 503 "not configured" response or fall back
to the deterministic template, and the tests assert those fallbacks. Issue accuracy
is measured against an offline keyword baseline rather than the model. This run does
not verify production deployment or the CI Python 3.11 / Node 20 runtime combination
locally, although CI passed on that combination for this commit.
