# Full-flow test data (dummy)

Everything here is synthetic. Use it to walk the whole app: worker intake →
payslip auto-extraction → case result → officer desk.

## 1. Start the services

```powershell
# API (terminal 1, from repo root)
.venv\Scripts\activate
uvicorn app.main:app --reload --app-dir api

# Web (terminal 2)
cd web
npm run dev
```

Open the printed Vite URL (usually http://localhost:5173).

## 2. Sample payslip image

`docs/samples/sample-payslip.png` — a synthetic Sri Lankan payslip for
"Sunrise Trading (Pvt) Ltd", pay period **2026-11**, Employee ID E-0427.

Upload it on the payslip step. Image extraction requires an internet connection and a
server-side `GEMINI_API_KEY`. If extraction is unavailable, enter the values manually.
Extraction is best-effort, so check and correct every field before confirming. The
expected synthetic values are:

| Field | Expected value |
|---|---|
| Basic salary | 45,000 |
| Total earnings | 52,000 |
| Overtime paid | 0 |
| Employee EPF | 3,600 |
| Employer EPF | 6,240 |
| Employer ETF | 1,560 |
| Net pay | 48,400 |
| Pay period | 2026-11 |

Check the values, press **Confirm these fields**, then continue.

## 3. Worker intake — dummy answers

### Scenario A: Unpaid EPF/ETF (main path)

| Question | Answer |
|---|---|
| Work sector | Shop |
| EPF paid by employer? | No |
| ETF paid by employer? | No |
| Months unpaid | 3 |
| Claimed amount (optional) | 85,000 |

Upload the sample payslip → **Prepare my case**.

### Scenario B: Unpaid overtime

| Question | Answer |
|---|---|
| Work sector | Shop |
| Hours in a normal week | 48 |
| Unpaid overtime hours this month | 40 |
| Claimed amount (optional) | 15,000 |

### Scenario C: Wrongful termination

| Question | Answer |
|---|---|
| Issue description | Worked 3 years in a shop. Terminated without notice or compensation. |

### Scenario D: Something else

| Question | Answer |
|---|---|
| Issue description | Salary paid late every month for 6 months. |

## 4. Officer desk

1. From the landing page choose **I am a labour officer**.
2. Access PIN: **1234** (demo PIN, asked on every entry).
3. The queue shows the case(s) submitted above, highest priority first.
4. Open a case, then try each action (reason text is required, e.g. "Verified
   with payslip"):
   - **Accept**
   - **Request documents**
   - **Reroute** to Wages desk
   - **Override priority** to 90
5. **Exit desk** closes the session; re-entering asks for the PIN again.

## 5. Voice (optional)

"Speak instead of typing" uses the Gemini Live API with the server's
`GEMINI_API_KEY`. Say answers out loud; they are recorded into the same facts.
