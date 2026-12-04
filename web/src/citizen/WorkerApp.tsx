import { lazy, Suspense, useEffect, useRef, useState } from "react";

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
  type NextQuestion,
} from "../lib/api";
import {
  documentTypeLabel,
  factLabel,
  payslipFieldLabel,
  type Messages,
} from "../i18n";

const LiveVoice = lazy(() => import("./LiveVoice"));

interface Props {
  language: Language;
  text: Messages;
  active: boolean;
  onFlowActive: (active: boolean) => void;
}

type IssueLabel = "epf" | "overtime" | "termination" | "unknown";

const issueChoices: Array<{ id: IssueType; label: IssueLabel }> = [
  { id: "unpaid_epf_etf", label: "epf" },
  { id: "unpaid_overtime", label: "overtime" },
  { id: "wrongful_termination", label: "termination" },
  { id: "unknown", label: "unknown" },
];

const manualPayslipFields = [
  "basic",
  "total_earnings",
  "ot_paid",
  "epf_employee",
  "epf_employer",
  "etf_employer",
  "net_pay",
  "pay_period",
] as const;

type ManualPayslipField = (typeof manualPayslipFields)[number];

function asString(value: string | number | null): string {
  return value == null ? "" : String(value);
}

export default function WorkerApp({ language, text, active, onFlowActive }: Props) {
  const [screen, setScreen] = useState<"welcome" | "form" | "result">("welcome");
  const [consent, setConsent] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [issue, setIssue] = useState<IssueType>("unpaid_epf_etf");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [nextQuestion, setNextQuestion] = useState<NextQuestion | null>(null);
  const [answerValue, setAnswerValue] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<DocumentExtraction | null>(null);
  const [extractedValues, setExtractedValues] = useState<Record<string, string>>({});
  const [manualEntryOpen, setManualEntryOpen] = useState(false);
  const [manualValues, setManualValues] = useState<Record<ManualPayslipField, string>>({
    basic: "",
    total_earnings: "",
    ot_paid: "",
    epf_employee: "",
    epf_employer: "",
    etf_employer: "",
    net_pay: "",
    pay_period: "",
  });
  const [payslipSaved, setPayslipSaved] = useState(false);
  const [result, setResult] = useState<CaseRecord | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  function clearSelectedPhoto() {
    setFile(null);
    setExtraction(null);
    setExtractedValues({});
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function setAnswer(fact: string, value: string) {
    setAnswers((current) => ({ ...current, [fact]: value }));
  }

  function acceptVoiceAnswer(fact: string, value: string, question: NextQuestion) {
    setAnswer(fact, value);
    setNextQuestion(question);
    setAnswerValue("");
  }

  useEffect(() => {
    setAnswerValue(nextQuestion?.fact ? answers[nextQuestion.fact] ?? "" : "");
  }, [nextQuestion?.fact]);

  async function begin() {
    setBusy(true);
    setError("");
    try {
      const session = await createSession(language, issue);
      setSessionId(session.session_id);
      setNextQuestion(session.next_question);
      setScreen("form");
      onFlowActive(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start a session.");
    } finally {
      setBusy(false);
    }
  }

  async function readPayslip(photo: File | null = file) {
    if (!sessionId || !photo) return;
    setBusy(true);
    setError("");
    try {
      const data = await extractPayslip(sessionId, photo);
      setExtraction(data);
      setExtractedValues(Object.fromEntries(data.fields.map((field) => [field.name, asString(field.value)])));
      setPayslipSaved(false);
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
      clearSelectedPhoto();
      setPayslipSaved(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save payslip fields.");
    } finally {
      setBusy(false);
    }
  }

  async function saveManualPayslip() {
    if (!sessionId) return;
    const values: Record<string, string | number | null> = {};
    for (const field of manualPayslipFields) {
      const value = manualValues[field].trim();
      if (!value) continue;
      if (field === "pay_period") {
        values[field] = value;
        continue;
      }
      const amount = Number(value);
      if (!Number.isFinite(amount) || amount < 0) {
        setError(text.invalidPayslipValue);
        return;
      }
      values[field] = amount;
    }
    if (Object.keys(values).length === 0) {
      setError(text.manualPayslipRequired);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await confirmPayslipFields(sessionId, values);
      setManualEntryOpen(false);
      setManualValues({
        basic: "",
        total_earnings: "",
        ot_paid: "",
        epf_employee: "",
        epf_employer: "",
        etf_employer: "",
        net_pay: "",
        pay_period: "",
      });
      setPayslipSaved(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save payslip fields.");
    } finally {
      setBusy(false);
    }
  }

  async function advanceQuestion() {
    if (!sessionId || !nextQuestion?.fact) return;
    if (!answerValue.trim()) {
      setError(text.answerRequired);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await submitAnswer(sessionId, nextQuestion.fact, answerValue);
      setAnswer(nextQuestion.fact, String(response.facts[nextQuestion.fact]));
      setNextQuestion(response.next_question);
      setAnswerValue("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save your answer.");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!sessionId || !nextQuestion?.done) return;
    setBusy(true);
    setError("");
    try {
      for (const [fact, value] of Object.entries(answers)) {
        if (fact !== "claimed_amount") {
          await submitAnswer(sessionId, fact, value);
        }
      }
      if ("claimed_amount" in answers) {
        await submitAnswer(sessionId, "claimed_amount", answers.claimed_amount.trim() || null);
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

  function startAnotherCase() {
    setScreen("welcome");
    setConsent(false);
    setSessionId("");
    setAnswers({});
    setNextQuestion(null);
    setAnswerValue("");
    clearSelectedPhoto();
    setManualEntryOpen(false);
    setManualValues({
      basic: "",
      total_earnings: "",
      ot_paid: "",
      epf_employee: "",
      epf_employer: "",
      etf_employer: "",
      net_pay: "",
      pay_period: "",
    });
    setPayslipSaved(false);
    setResult(null);
    setError("");
    onFlowActive(false);
  }

  if (screen === "welcome") {
    return (
      <section className="worker-card">
        <div className="eyebrow">GRAMASAHAYA · {text.brandSubtitle}</div>
        <h1>{text.welcomeTitle}</h1>
        <p className="lead">{text.welcomeBody}</p>
        <div className="notice">{text.privacy}</div>
        <div className="notice">{text.introNotice}</div>
        <label className="field issue-choice">
          <span>{text.chooseIssue}</span>
          <select disabled={busy} value={issue} onChange={(event) => setIssue(event.target.value as IssueType)}>
            {issueChoices.map(({ id, label }) => <option value={id} key={id}>{text[label]}</option>)}
          </select>
        </label>
        <label className="consent-row">
          <input type="checkbox" disabled={busy} checked={consent} onChange={(event) => setConsent(event.target.checked)} />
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
        {result.explanation && <p className="explanation">{result.explanation}</p>}
        {Object.keys(result.facts).length > 0 && (
          <div className="notice">
            <strong>{text.caseSummary}</strong>
            <dl className="case-facts">
              {Object.entries(result.facts).map(([name, value]) => (
                <div key={name}>
                  <dt>{factLabel(name, text)}</dt>
                  <dd>{typeof value === "boolean" ? (value ? text.yes : text.no) : String(value)}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        {result.evidence.map((item, index) => (
          <div className="notice" key={`${item.type}-${index}`}>
            <strong>
              {documentTypeLabel(item.type, text)}
              {item.confirmed_by_user && ` · ${text.confirmedByYou}`}
            </strong>
            <ul>
              {Object.entries(item.fields).map(([name, value]) => (
                <li key={name}>{payslipFieldLabel(name, text)}: {value ?? "—"}</li>
              ))}
            </ul>
          </div>
        ))}
        {(result.calculation.computed !== null || result.calculation.gap !== null) && (
          <div className="notice">
            <strong>{text.calculation}</strong>
            <ul>
              {result.calculation.computed !== null && (
                <li>{text.computedAmount}: LKR {result.calculation.computed.toFixed(2)}</li>
              )}
              {result.calculation.gap !== null && (
                <li>{text.unpaidDifference}: LKR {result.calculation.gap.toFixed(2)}</li>
              )}
            </ul>
          </div>
        )}
        {result.citations.length > 0 && (
          <div className="notice">
            <strong>{text.citations}</strong>
            <ul>
              {result.citations.map((citation) => (
                <li key={citation.rule_id}>
                  {text.source}: {citation.source_id} · {text.clause}: {citation.clause}
                  {citation.page != null && <> · {text.page}: {citation.page}</>}
                </li>
              ))}
            </ul>
          </div>
        )}
        {result.missing_documents.length > 0 && (
          <div className="notice">
            <strong>{text.missing}</strong>
            <ul>{result.missing_documents.map((item) => <li key={item}>{documentTypeLabel(item, text)}</li>)}</ul>
          </div>
        )}
        <p className="disclaimer">{text.disclaimer}</p>
        <div className="result-actions no-print">
          <button className="secondary-button" onClick={() => window.print()}>{text.printCase}</button>
          <button className="secondary-button" onClick={startAnotherCase}>{text.newCase}</button>
        </div>
      </section>
    );
  }

  return (
    <section className="worker-card">
      <div className="eyebrow">GRAMASAHAYA · {text.newCaseStep}</div>
      <h1>{text[issueChoices.find((choice) => choice.id === issue)?.label ?? "unknown"]}</h1>

      <Suspense fallback={<p className="muted">{text.voiceLoading}</p>}>
        <LiveVoice
          sessionId={sessionId}
          language={language}
          text={text}
          enabled={active}
          questionText={nextQuestion?.question ? nextQuestion.question[language] : null}
          onAnswer={acceptVoiceAnswer}
        />
      </Suspense>

      {nextQuestion && !nextQuestion.done && nextQuestion.question && nextQuestion.fact && (
        <div className="question-card">
          <div className="eyebrow">{text.questionProgress}</div>
          <h2 id="intake-question">{nextQuestion.question[language]}</h2>
          {nextQuestion.fact === "sector" ? (
            <label className="field">
              <span>{text.sector}</span>
              <select
                aria-labelledby="intake-question"
                disabled={busy}
                value={answerValue}
                onChange={(event) => setAnswerValue(event.target.value)}
              >
                <option value="">—</option>
                <option value="shop">{text.shop}</option>
                <option value="office">{text.office}</option>
                <option value="other">{text.otherSector}</option>
              </select>
            </label>
          ) : ["epf_paid_by_employer", "etf_paid_by_employer"].includes(nextQuestion.fact) ? (
            <div className="field">
              <select
                aria-labelledby="intake-question"
                disabled={busy}
                value={answerValue}
                onChange={(event) => setAnswerValue(event.target.value)}
              >
                <option value="">—</option>
                <option value="yes">{text.yes}</option>
                <option value="no">{text.no}</option>
              </select>
            </div>
          ) : nextQuestion.fact === "issue_summary" ? (
            <div className="field">
              <textarea
                aria-labelledby="intake-question"
                disabled={busy}
                rows={4}
                maxLength={500}
                value={answerValue}
                onChange={(event) => setAnswerValue(event.target.value)}
              />
              <small>{text.issueSummaryHint}</small>
            </div>
          ) : (
            <div className="field">
              <input
                aria-labelledby="intake-question"
                disabled={busy}
                type="number"
                min={0}
                step="any"
                value={answerValue}
                onChange={(event) => setAnswerValue(event.target.value)}
              />
            </div>
          )}
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="primary-button" disabled={busy} onClick={() => void advanceQuestion()}>
            {busy ? text.working : text.continue}
          </button>
        </div>
      )}

      {nextQuestion?.done && (issue === "unpaid_overtime" || issue === "unpaid_epf_etf") && (
        <label className="field optional-claim-field">
          <span>{text.claimedAmount}</span>
          <input
            type="number"
            min={0}
            step="any"
            value={answers.claimed_amount ?? ""}
            onChange={(event) => setAnswer("claimed_amount", event.target.value)}
          />
        </label>
      )}

      {nextQuestion?.done && Object.keys(answers).some((fact) => fact !== "claimed_amount") && (
        <div className="question-card">
          <div className="eyebrow">{text.reviewAnswers}</div>
          <p className="muted">{text.reviewAnswersHint}</p>
          {Object.entries(answers)
            .filter(([fact]) => fact !== "claimed_amount")
            .map(([fact, value]) => (
              <label className="field" key={fact}>
                <span>{factLabel(fact, text)}</span>
                {fact === "sector" ? (
                  <select
                    disabled={busy}
                    value={value}
                    onChange={(event) => setAnswer(fact, event.target.value)}
                  >
                    <option value="shop">{text.shop}</option>
                    <option value="office">{text.office}</option>
                    <option value="other">{text.otherSector}</option>
                  </select>
                ) : ["epf_paid_by_employer", "etf_paid_by_employer"].includes(fact) ? (
                  <select
                    disabled={busy}
                    value={value}
                    onChange={(event) => setAnswer(fact, event.target.value)}
                  >
                    <option value="true">{text.yes}</option>
                    <option value="false">{text.no}</option>
                  </select>
                ) : fact === "issue_summary" ? (
                  <>
                    <textarea
                      disabled={busy}
                      rows={4}
                      maxLength={500}
                      value={value}
                      onChange={(event) => setAnswer(fact, event.target.value)}
                    />
                    <small>{text.issueSummaryHint}</small>
                  </>
                ) : (
                  <input
                    disabled={busy}
                    type="number"
                    min={0}
                    step="any"
                    value={value}
                    onChange={(event) => setAnswer(fact, event.target.value)}
                  />
                )}
              </label>
            ))}
        </div>
      )}

      <div className="upload-panel">
        {payslipSaved && <p className="success-message" role="status">{text.payslipSaved}</p>}
        {!manualEntryOpen && (
          <>
            <label className="field">
              <span>{text.payslip}</span>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                disabled={busy}
                onChange={(event) => {
                  const chosen = event.target.files?.[0] ?? null;
                  setFile(chosen);
                  setExtraction(null);
                  setExtractedValues({});
                  setPayslipSaved(false);
                  setError("");
                  if (chosen) void readPayslip(chosen);
                }}
              />
              <small className="field-hint">{text.payslipAutoHint}</small>
            </label>
            {file && !extraction && busy && (
              <p className="success-message" role="status">{text.readingPayslip}</p>
            )}
            <div className="upload-actions">
              {file && (
                <button
                  className="secondary-button"
                  disabled={busy}
                  onClick={() => {
                    clearSelectedPhoto();
                    setError("");
                  }}
                >
                  {text.removePhoto}
                </button>
              )}
              {file && !extraction && !busy && (
                <button className="secondary-button" onClick={() => void readPayslip()}>
                  {text.extract}
                </button>
              )}
              {!extraction && (
                <button
                  className="secondary-button"
                  disabled={busy}
                  onClick={() => {
                    clearSelectedPhoto();
                    setManualEntryOpen(true);
                    setError("");
                  }}
                >
                  {text.manualPayslipEntry}
                </button>
              )}
            </div>
          </>
        )}
        {extraction && (
          <div className="extraction-fields">
            <p className="field-hint">{text.fieldReviewHint}</p>
            {extraction.fields.map((field) => (
              <label className="field compact-field" key={field.name}>
                <span>{payslipFieldLabel(field.name, text)}</span>
                <input
                  disabled={busy}
                  type={field.name === "pay_period" ? "text" : "number"}
                  min={field.name === "pay_period" ? undefined : 0}
                  step="any"
                  value={extractedValues[field.name] ?? ""}
                  onChange={(event) =>
                    setExtractedValues((current) => ({ ...current, [field.name]: event.target.value }))
                  }
                />
                {field.needs_review && <small>{text.needsReview}</small>}
              </label>
            ))}
            <button className="secondary-button" disabled={busy} onClick={confirmFields}>{text.confirmFields}</button>
          </div>
        )}
        {manualEntryOpen && (
          <div className="manual-payslip-fields">
            <p className="field-hint">{text.manualPayslipHint}</p>
            {manualPayslipFields.map((field) => (
              <label className="field compact-field" key={field}>
                <span>{payslipFieldLabel(field, text)}</span>
                <input
                  disabled={busy}
                  type={field === "pay_period" ? "text" : "number"}
                  min={field === "pay_period" ? undefined : 0}
                  step="any"
                  value={manualValues[field]}
                  onChange={(event) =>
                    setManualValues((current) => ({ ...current, [field]: event.target.value }))
                  }
                />
              </label>
            ))}
            <div className="upload-actions">
              <button className="secondary-button" disabled={busy} onClick={() => void saveManualPayslip()}>
                {busy ? text.working : text.savePayslipDetails}
              </button>
              <button className="secondary-button" disabled={busy} onClick={() => setManualEntryOpen(false)}>
                {text.cancel}
              </button>
            </div>
          </div>
        )}
      </div>

      {error && <p className="error-message" role="alert">{error}</p>}
      {nextQuestion?.done && (
        <button className="primary-button" disabled={busy} onClick={submit}>
          {busy ? text.working : text.submitCase}
        </button>
      )}
    </section>
  );
}
