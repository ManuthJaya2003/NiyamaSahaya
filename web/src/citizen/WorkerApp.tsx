import { lazy, Suspense, useState } from "react";

import {
  confirmPayslipFields,
  createSession,
  extractPayslip,
  submitAnswer,
  submitSession,
  type CaseRecord,
  type DocumentExtraction,
  type IssueType,
  type Language,
} from "../lib/api";
import type { Messages } from "../i18n";

const LiveVoice = lazy(() => import("./LiveVoice"));

interface Props {
  language: Language;
  text: Messages;
}

type IssueLabel = "epf" | "overtime" | "termination" | "unknown";

const issueChoices: Array<{ id: IssueType; label: IssueLabel }> = [
  { id: "unpaid_epf_etf", label: "epf" },
  { id: "unpaid_overtime", label: "overtime" },
  { id: "wrongful_termination", label: "termination" },
  { id: "unknown", label: "unknown" },
];

const fieldLabels: Record<string, string> = {
  basic: "Basic salary",
  total_earnings: "Total earnings",
  ot_paid: "Overtime paid",
  epf_employee: "EPF employee contribution",
  epf_employer: "EPF employer contribution",
  etf_employer: "ETF employer contribution",
  net_pay: "Net pay",
  pay_period: "Pay period",
};

function asString(value: string | number | null): string {
  return value == null ? "" : String(value);
}

export default function WorkerApp({ language, text }: Props) {
  const [screen, setScreen] = useState<"welcome" | "form" | "result">("welcome");
  const [consent, setConsent] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [issue, setIssue] = useState<IssueType>("unpaid_epf_etf");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<DocumentExtraction | null>(null);
  const [extractedValues, setExtractedValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<CaseRecord | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function setAnswer(fact: string, value: string) {
    setAnswers((current) => ({ ...current, [fact]: value }));
  }

  async function begin() {
    setBusy(true);
    setError("");
    try {
      const session = await createSession(language);
      setSessionId(session.session_id);
      setScreen("form");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start a session.");
    } finally {
      setBusy(false);
    }
  }

  async function readPayslip() {
    if (!sessionId || !file) return;
    setBusy(true);
    setError("");
    try {
      const data = await extractPayslip(sessionId, file);
      setExtraction(data);
      setExtractedValues(Object.fromEntries(data.fields.map((field) => [field.name, asString(field.value)])));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not read the payslip.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmFields() {
    if (!sessionId || !extraction) return;
    setBusy(true);
    setError("");
    try {
      const values = Object.fromEntries(
        extraction.fields.map((field) => [field.name, extractedValues[field.name] || null]),
      );
      await confirmPayslipFields(sessionId, values);
      setExtraction(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save payslip fields.");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!sessionId) return;
    setBusy(true);
    setError("");
    try {
      const facts: Array<[string, unknown]> = [];
      if (issue === "unpaid_overtime") {
        facts.push(["sector", answers.sector ?? ""]);
        facts.push(["weekly_hours", answers.weekly_hours ?? ""]);
        facts.push(["overtime_hours_month", answers.overtime_hours_month ?? ""]);
      } else if (issue === "unpaid_epf_etf") {
        facts.push(["epf_paid_by_employer", answers.epf_paid_by_employer ?? ""]);
        facts.push(["months_unpaid", answers.months_unpaid ?? ""]);
      }
      if (answers.claimed_amount) facts.push(["claimed_amount", answers.claimed_amount]);
      for (const [fact, value] of facts) {
        if (value !== "") await submitAnswer(sessionId, fact, value);
      }
      const submitted = await submitSession(sessionId, issue);
      setResult(submitted.case);
      setScreen("result");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not prepare your case.");
    } finally {
      setBusy(false);
    }
  }

  if (screen === "welcome") {
    return (
      <section className="worker-card">
        <div className="eyebrow">GRAMASAHAYA · LABOUR SUPPORT</div>
        <h1>{text.welcomeTitle}</h1>
        <p className="lead">{text.welcomeBody}</p>
        <div className="notice">{text.privacy}</div>
        <label className="consent-row">
          <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
          <span>{text.consent}</span>
        </label>
        <button className="primary-button" disabled={!consent || busy} onClick={begin}>
          {busy ? text.working : text.continue}
        </button>
        {error && <p className="error-message" role="alert">{error}</p>}
      </section>
    );
  }

  if (screen === "result" && result) {
    const outcomeText = {
      supported: text.supported,
      not_supported: text.notSupported,
      needs_officer: text.needsOfficer,
    }[result.verdict.result];
    return (
      <section className="worker-card result-card">
        <div className="eyebrow">{text.result}</div>
        <h1>{outcomeText}</h1>
        <p className="case-reference">{text.caseId}: {result.case_id}</p>
        {result.verdict.rule_ids.length === 0 && <div className="notice">{text.ruleNotice}</div>}
        <p className="explanation">{result.explanation}</p>
        {result.missing_documents.length > 0 && (
          <div className="notice">
            <strong>{text.missing}</strong>
            <ul>{result.missing_documents.map((item) => <li key={item}>{item.replaceAll("_", " ")}</li>)}</ul>
          </div>
        )}
        <p className="disclaimer">{text.disclaimer}</p>
        <button className="secondary-button" onClick={() => window.location.reload()}>{text.newCase}</button>
      </section>
    );
  }

  const fieldInput = (
    key: string,
    label: string,
    type: "text" | "number" = "number",
    min?: number,
  ) => (
    <label className="field" key={key}>
      <span>{label}</span>
      <input
        type={type}
        min={min}
        step={type === "number" ? "any" : undefined}
        value={answers[key] ?? ""}
        onChange={(event) => setAnswer(key, event.target.value)}
      />
    </label>
  );

  return (
    <section className="worker-card">
      <div className="eyebrow">GRAMASAHAYA · NEW CASE</div>
      <h1>{text.complaintType}</h1>
      <label className="field">
        <span>{text.complaintType}</span>
        <select value={issue} onChange={(event) => setIssue(event.target.value as IssueType)}>
          {issueChoices.map(({ id, label }) => <option value={id} key={id}>{text[label]}</option>)}
        </select>
      </label>

      <Suspense fallback={<p className="muted">{text.voiceConnecting}</p>}>
        <LiveVoice
          sessionId={sessionId}
          language={language}
          text={text}
          onAnswer={setAnswer}
        />
      </Suspense>

      {issue === "unpaid_overtime" && (
        <div className="form-grid">
          <label className="field">
            <span>{text.sector}</span>
            <select value={answers.sector ?? ""} onChange={(event) => setAnswer("sector", event.target.value)}>
              <option value="">—</option>
              <option value="shop">{text.shop}</option>
              <option value="office">{text.office}</option>
              <option value="other">{text.otherSector}</option>
            </select>
          </label>
          {fieldInput("weekly_hours", text.weeklyHours, "number", 0)}
          {fieldInput("overtime_hours_month", text.overtimeHours, "number", 0)}
        </div>
      )}

      {issue === "unpaid_epf_etf" && (
        <div className="form-grid">
          <label className="field">
            <span>{text.epfPaid}</span>
            <select value={answers.epf_paid_by_employer ?? ""} onChange={(event) => setAnswer("epf_paid_by_employer", event.target.value)}>
              <option value="">—</option>
              <option value="yes">{text.yes}</option>
              <option value="no">{text.no}</option>
            </select>
          </label>
          {fieldInput("months_unpaid", text.monthsUnpaid, "number", 0)}
        </div>
      )}

      {issue !== "wrongful_termination" && issue !== "unknown" &&
        fieldInput("claimed_amount", text.claimedAmount, "number", 0)}

      <div className="upload-panel">
        <label className="field">
          <span>{text.payslip}</span>
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            capture="environment"
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setExtraction(null);
            }}
          />
        </label>
        {file && !extraction && (
          <button className="secondary-button" disabled={busy} onClick={readPayslip}>{text.extract}</button>
        )}
        {extraction && (
          <div className="extraction-fields">
            <p className="field-hint">Check and correct each value before confirming.</p>
            {extraction.fields.map((field) => (
              <label className="field compact-field" key={field.name}>
                <span>{fieldLabels[field.name] ?? field.name}</span>
                <input
                  type={field.name === "pay_period" ? "text" : "number"}
                  min={field.name === "pay_period" ? undefined : 0}
                  step="any"
                  value={extractedValues[field.name] ?? ""}
                  onChange={(event) =>
                    setExtractedValues((current) => ({ ...current, [field.name]: event.target.value }))
                  }
                />
                {field.needs_review && <small>Needs your review</small>}
              </label>
            ))}
            <button className="secondary-button" disabled={busy} onClick={confirmFields}>{text.confirmFields}</button>
          </div>
        )}
      </div>

      {error && <p className="error-message" role="alert">{error}</p>}
      <button className="primary-button" disabled={busy} onClick={submit}>
        {busy ? text.working : text.submitCase}
      </button>
    </section>
  );
}
