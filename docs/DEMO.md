# Local demo guide

This project is a prototype, not an official service or a source of legal advice. Use synthetic information only.

## Start the demo

Follow the setup steps in the repository [README](../README.md). In `.env`, set:

```dotenv
DEMO_RULES=1
DATABASE_PATH=data/demo.sqlite3
```

Restart the API after changing `.env`. `DEMO_RULES=1` opts into the unverified rules in `rules/demo/labour/demo.json`; they are labelled DEMO in citations and are not law. Set `DEMO_RULES=0` when you do not want demo rules loaded.

Gemini-powered payslip extraction and Live voice are optional and need a server-side `GEMINI_API_KEY`. The typed worker flow and the demo evaluation runner do not require a key.

## Try the worker-to-officer flow

1. Open `http://localhost:5173` and choose the worker view.
2. Select a complaint type and enter invented answers. The repository's [sample test data](samples/TEST_DATA.md) has synthetic examples.
3. If testing payslip extraction, use the synthetic sample image and verify every extracted field before submitting. Manual entry is also available.
4. Submit the case, then open the officer view. The local demo PIN is `1234`; it is a client-side gate, not real authentication.
5. Review the case and try an officer action with a reason.

The local database at `data/demo.sqlite3` retains submitted demo cases. It is ignored by Git; do not share it if you have put anything other than synthetic data in it.

## Demo calculation limits

- The months-unpaid answer affects case priority; the demo contribution amount is calculated for one monthly payslip and is not multiplied by the number of unpaid months.
- The demo overtime calculation uses the payslip's basic-pay field. It does not include every remuneration component that may matter legally.
- These figures are illustrative only, not estimates of total legal arrears or a worker's entitlement. An officer must review the case.

## Run the deterministic demo checks

From the repository root:

```powershell
python eval\run_demo_eval.py
```

This runs five synthetic smoke cases against the explicitly enabled demo rules. It does not call Gemini, verify legislation, evaluate voice or payslip extraction, or measure legal accuracy. Its output must not be presented as a legal evaluation.

## Before any real use

Do not use the demo pack to assess real complaints. Verified legal rules, independent expected results, native-language review, real authentication, and a reviewed privacy and deployment process are still required.
