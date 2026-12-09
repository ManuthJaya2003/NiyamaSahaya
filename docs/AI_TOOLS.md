# AI tool use and data handling

NiyamaSahaya is a demonstration prototype. AI-generated content is not legal advice, and automated results are not official decisions. Use synthetic information only.

## Where AI is used

- **Payslip extraction:** the FastAPI service sends an uploaded payslip image to the configured Gemini model and parses its response into an allowlist of payroll fields. The image is processed in memory rather than saved to disk. Workers must check and confirm extracted fields before they can be used as evidence.
- **Issue classification:** the triage code may send a complaint description to Gemini when the issue type is unknown. It accepts only a known issue label; failures or unrecognized responses become `unknown`.
- **Explanation wording:** Gemini may rephrase a code-generated case explanation. The response is checked for unsupported numbers; invalid or unavailable model output falls back to a code-generated template.
- **Live voice:** the browser captures microphone audio and connects to Gemini Live using a short-lived token issued by the API. Voice uses an online service and requires an internet connection.

## What remains deterministic

The Python rule engine evaluates rules and calculates amounts, unpaid gaps, required documents, priority, and destination desk. Gemini does not select rule verdicts or calculate these values. The demo rules are unverified and are not legal sources.

## Data and credentials

- Payslip images and microphone audio can contain identifying information and are sent to the configured external AI service for the features above. Do not upload real documents or speak real names, NICs, phone numbers, addresses, or complaint details.
- NIC and phone masking applies to supported typed free-text answers, officer queue responses, and formatted application logs. It does not redact image or audio contents before they are sent to Gemini.
- Keep `GEMINI_API_KEY` on the server in a local `.env` file or managed secret store. Never add it to frontend code or commit it.
- The prototype's officer PIN is client-side only and is not authentication. Do not use the app for real cases or production service.

See `api/app/agents/triage.py`, `api/app/agents/payslip_extractor.py`, `api/app/agents/explainer.py`, and `web/src/citizen/LiveVoice.tsx` for implementation details.
