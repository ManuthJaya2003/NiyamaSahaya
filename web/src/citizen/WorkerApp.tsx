import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";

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
import { isInvalidNumericAnswer, isNumericInputAllowed } from "./answerValidation";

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

type FieldKind = "yesno" | "number" | "sector" | "summary";

interface IntakeField {
  fact: string;
  kind: FieldKind;
  labelKey: "epfPaid" | "etfPaid" | "monthsUnpaid" | "weeklyHours" | "overtimeHours" | "sector" | "issueSummary";
}

/** All intake questions for an issue, shown in a single window. */
const intakeFields: Record<IssueType, IntakeField[]> = {
  unpaid_epf_etf: [
    { fact: "epf_paid_by_employer", kind: "yesno", labelKey: "epfPaid" },
    { fact: "etf_paid_by_employer", kind: "yesno", labelKey: "etfPaid" },
    { fact: "months_unpaid", kind: "number", labelKey: "monthsUnpaid" },
  ],
  unpaid_overtime: [
    { fact: "sector", kind: "sector", labelKey: "sector" },
    { fact: "weekly_hours", kind: "number", labelKey: "weeklyHours" },
    { fact: "overtime_hours_month", kind: "number", labelKey: "overtimeHours" },
  ],
  wrongful_termination: [
    { fact: "issue_summary", kind: "summary", labelKey: "issueSummary" },
  ],
  unknown: [
    { fact: "issue_summary", kind: "summary", labelKey: "issueSummary" },
  ],
};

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

const emptyManualValues: Record<ManualPayslipField, string> = {
  basic: "",
  total_earnings: "",
  ot_paid: "",
  epf_employee: "",
  epf_employer: "",
  etf_employer: "",
  net_pay: "",
  pay_period: "",
};

function asString(value: string | number | null): string {
  return value == null ? "" : String(value);
}

function answerKindValue(kind: FieldKind, value: string): boolean | number | string {
  if (kind === "yesno") return value === "yes";
  if (kind === "number") return value === "" ? "" : Number(value);
  return value;
}

/** Voice returns booleans as "true"/"false"; the form uses "yes"/"no". */
function normalizeAnswer(fact: string, value: string, fields: IntakeField[]): string {
  const kind = fields.find((field) => field.fact === fact)?.kind;
  if (kind === "yesno") {
    if (value === "true") return "yes";
    if (value === "false") return "no";
  }
  return value;
}

/** Does the local answer already match what the session has saved? */
function sameAsSaved(kind: FieldKind, saved: unknown, value: string): boolean {
  if (kind === "yesno") {
    const normalized = saved === true ? "yes" : saved === false ? "no" : String(saved);
    return normalized === value;
  }
  return String(saved) === value;
}

export default function WorkerApp({ language, text, active, onFlowActive }: Props) {
  const [screen, setScreen] = useState<"welcome" | "form" | "result">("welcome");
  const [consent, setConsent] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [issue, setIssue] = useState<IssueType>("unpaid_epf_etf");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [sessionFacts, setSessionFacts] = useState<Record<string, unknown>>({});
  const [nextQuestion, setNextQuestion] = useState<NextQuestion | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<DocumentExtraction | null>(null);
  const [extractedValues, setExtractedValues] = useState<Record<string, string>>({});
  const [manualEntryOpen, setManualEntryOpen] = useState(false);
  const [manualValues, setManualValues] = useState<Record<ManualPayslipField, string>>(emptyManualValues);
  const [payslipSaved, setPayslipSaved] = useState(false);
  const [result, setResult] = useState<CaseRecord | null>(null);
  const [error, setError] = useState("");
  const [numericInputErrors, setNumericInputErrors] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const fields = intakeFields[issue];
  const allAnswered = useMemo(
    () => fields.every((field) => (answers[field.fact] ?? "").trim() !== ""),
    [fields, answers],
  );
  const invalidIntakeField = fields.find(
    (field) =>
      field.kind === "number" &&
      (numericInputErrors[field.fact] ||
        isInvalidNumericAnswer(
          answers[field.fact] ?? "",
          field.fact === "months_unpaid",
        )),
  );
  const invalidClaimedAmount =
    numericInputErrors.claimed_amount || isInvalidNumericAnswer(answers.claimed_amount ?? "");
  const hasInvalidAnswer = Boolean(invalidIntakeField || invalidClaimedAmount);
  const hasInvalidExtractedValue =
    extraction?.fields.some(
      (field) =>
        field.name !== "pay_period" &&
        (numericInputErrors[`extracted:${field.name}`] ||
          isInvalidNumericAnswer(extractedValues[field.name] ?? "")),
    ) ?? false;
  const hasInvalidManualValue = manualPayslipFields.some(
    (field) =>
      field !== "pay_period" &&
      (numericInputErrors[`manual:${field}`] ||
        isInvalidNumericAnswer(manualValues[field])),
  );

  function clearSelectedPhoto() {
    setFile(null);
    setExtraction(null);
    setExtractedValues({});
    setNumericInputErrors((current) =>
      Object.fromEntries(
        Object.entries(current).filter(([field]) => !field.startsWith("extracted:")),
      ),
    );
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function clearNumericInputErrors(prefix: string) {
    setNumericInputErrors((current) =>
      Object.fromEntries(
        Object.entries(current).filter(([field]) => !field.startsWith(prefix)),
      ),
    );
  }

  function updateNumericInput(
    field: string,
    value: string,
    update: (value: string) => void,
  ) {
    setError("");
    if (!isNumericInputAllowed(value)) {
      setNumericInputErrors((current) => ({ ...current, [field]: true }));
      return;
    }
    setNumericInputErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
    update(value);
  }

  function setAnswer(fact: string, value: string) {
    setAnswers((current) => ({ ...current, [fact]: value }));
    setError("");
  }

  /** Voice answers come back already submitted to the session. */
  function acceptVoiceAnswer(fact: string, value: string, question: NextQuestion) {
    const normalized = normalizeAnswer(fact, value, fields);
    setAnswer(fact, normalized);
    setSessionFacts((current) => ({ ...current, [fact]: normalized }));
    setNextQuestion(question);
  }

  const voiceQuestionText = useMemo(() => {
    const pending = fields.find((field) => (answers[field.fact] ?? "").trim() === "");
    return pending ? text[pending.labelKey] : null;
  }, [fields, answers, text]);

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
      setManualValues(emptyManualValues);
      clearNumericInputErrors("manual:");
      setPayslipSaved(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save payslip fields.");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!sessionId || busy) return;
    if (!allAnswered) {
      setError(text.answerRequired);
      return;
    }
    if (hasInvalidAnswer) {
      setError(
        numericInputErrors[invalidIntakeField?.fact ?? "claimed_amount"]
          ? text.invalidNumericInput
          : invalidIntakeField?.fact === "months_unpaid"
            ? text.invalidMonthsValue
            : text.invalidNumericValue,
      );
      return;
    }
    setBusy(true);
    setError("");
    try {
      // Track the engine's next question locally: setState is asynchronous
      // and would leave the loop reading a stale value.
      let question = nextQuestion;

      // 1. Push corrections for answers already saved to the session.
      for (const field of fields) {
        const value = answers[field.fact];
        const saved = sessionFacts[field.fact];
        if (saved !== undefined && !sameAsSaved(field.kind, saved, value)) {
          const response = await submitAnswer(sessionId, field.fact, answerKindValue(field.kind, value));
          setSessionFacts(response.facts);
          question = response.next_question;
        }
      }

      // 2. Answer any questions the engine still requires, in its order.
      let guard = 0;
      while (question && !question.done && guard < 20) {
        guard += 1;
        const fact = question.fact;
        if (!fact) break;
        const value = answers[fact];
        if (value === undefined || value.trim() === "") {
          setError(text.answerRequired);
          return;
        }
        const kind = (fields.find((field) => field.fact === fact)?.kind ?? "summary") as FieldKind;
        const response = await submitAnswer(sessionId, fact, answerKindValue(kind, value));
        setSessionFacts(response.facts);
        question = response.next_question;
      }
      setNextQuestion(question);

      if (question && !question.done) {
        setError(text.answerRequired);
        return;
      }

      // 3. Optional claimed amount.
      if ("claimed_amount" in answers) {
        const response = await submitAnswer(
          sessionId,
          "claimed_amount",
          answers.claimed_amount.trim() || null,
        );
        setSessionFacts(response.facts);
      }
      // 4. Prepare the case.
      const submitted = await submitSession(sessionId, issue);
      setResult(submitted.case);
      setScreen("result");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not prepare your case.");
    } finally {
      setBusy(false);
    }
  }

  /** Abandon this intake and go back to the issue selector. */
  function changeIssue() {
    const hasInput =
      Object.values(answers).some((value) => value.trim() !== "") || extraction !== null || file !== null;
    if (hasInput && !window.confirm(text.changeIssueConfirm)) return;
    setScreen("welcome");
    setSessionId("");
    setAnswers({});
    setSessionFacts({});
    setNextQuestion(null);
    setNumericInputErrors({});
    clearSelectedPhoto();
    setManualEntryOpen(false);
    setManualValues(emptyManualValues);
    setPayslipSaved(false);
    setError("");
    onFlowActive(false);
  }

  function startAnotherCase() {
    setScreen("welcome");
    setConsent(false);
    setSessionId("");
    setAnswers({});
    setSessionFacts({});
    setNextQuestion(null);
    setNumericInputErrors({});
    clearSelectedPhoto();
    setManualEntryOpen(false);
    setManualValues(emptyManualValues);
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
      <div className="change-issue-row">
        <button type="button" className="ghost-button" onClick={changeIssue}>
          ← {text.changeIssue}
        </button>
      </div>

      <Suspense fallback={<p className="muted">{text.voiceLoading}</p>}>
        <LiveVoice
          sessionId={sessionId}
          language={language}
          text={text}
          enabled={active}
          questionText={voiceQuestionText}
          onAnswer={acceptVoiceAnswer}
        />
      </Suspense>

      <div className="question-card">
        <div className="eyebrow">{text.allQuestions}</div>
        <p className="muted">{text.allQuestionsHint}</p>
        <div className="form-grid">
          {fields.map((field) => {
            const value = answers[field.fact] ?? "";
            const invalidCharacter = numericInputErrors[field.fact] ?? false;
            const invalid =
              field.kind === "number" &&
              (invalidCharacter ||
                isInvalidNumericAnswer(value, field.fact === "months_unpaid"));
            const errorId = `${field.fact}-error`;
            return (
              <label className="field" key={field.fact}>
                <span>{text[field.labelKey]}</span>
                {field.kind === "sector" ? (
                  <select
                    disabled={busy}
                    value={answers[field.fact] ?? ""}
                    onChange={(event) => setAnswer(field.fact, event.target.value)}
                  >
                    <option value="">—</option>
                    <option value="shop">{text.shop}</option>
                    <option value="office">{text.office}</option>
                    <option value="other">{text.otherSector}</option>
                  </select>
                ) : field.kind === "yesno" ? (
                  <select
                    disabled={busy}
                    value={answers[field.fact] ?? ""}
                    onChange={(event) => setAnswer(field.fact, event.target.value)}
                  >
                    <option value="">—</option>
                    <option value="yes">{text.yes}</option>
                    <option value="no">{text.no}</option>
                  </select>
                ) : field.kind === "summary" ? (
                  <textarea
                    disabled={busy}
                    rows={4}
                    maxLength={500}
                    value={answers[field.fact] ?? ""}
                    onChange={(event) => setAnswer(field.fact, event.target.value)}
                  />
                ) : (
                  <input
                    disabled={busy}
                    type="text"
                    inputMode={field.fact === "months_unpaid" ? "numeric" : "decimal"}
                    value={value}
                    aria-invalid={invalid}
                    aria-describedby={invalid ? errorId : undefined}
                    onChange={(event) =>
                      updateNumericInput(
                        field.fact,
                        event.target.value,
                        (nextValue) => setAnswer(field.fact, nextValue),
                      )
                    }
                  />
                )}
                {invalid && (
                  <small className="field-error" id={errorId} role="alert">
                    {invalidCharacter
                      ? text.invalidNumericInput
                      : field.fact === "months_unpaid"
                      ? text.invalidMonthsValue
                      : text.invalidNumericValue}
                  </small>
                )}
              </label>
            );
          })}
        </div>
      </div>

      <div className="upload-panel">
        <div className="eyebrow">{text.payslipSection}</div>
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
              <p className="success-message loading-note" role="status">{text.readingPayslip}</p>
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
            {extraction.fields.map((field) => {
              const isNumeric = field.name !== "pay_period";
              const value = extractedValues[field.name] ?? "";
              const errorKey = `extracted:${field.name}`;
              const invalidCharacter = numericInputErrors[errorKey] ?? false;
              const invalid =
                isNumeric &&
                (invalidCharacter || isInvalidNumericAnswer(value));
              const errorId = `extracted-${field.name}-error`;
              return (
                <label className="field compact-field" key={field.name}>
                  <span>{payslipFieldLabel(field.name, text)}</span>
                  <input
                    disabled={busy}
                    type="text"
                    inputMode={isNumeric ? "decimal" : undefined}
                    value={value}
                    aria-invalid={invalid}
                    aria-describedby={invalid ? errorId : undefined}
                    onChange={(event) => {
                      const nextValue = event.target.value;
                      if (isNumeric) {
                        updateNumericInput(errorKey, nextValue, (validValue) =>
                          setExtractedValues((current) => ({
                            ...current,
                            [field.name]: validValue,
                          })),
                        );
                      } else {
                        setError("");
                        setExtractedValues((current) => ({
                          ...current,
                          [field.name]: nextValue,
                        }));
                      }
                    }}
                  />
                  {field.needs_review && <small>{text.needsReview}</small>}
                  {invalid && (
                    <small className="field-error" id={errorId} role="alert">
                      {invalidCharacter
                        ? text.invalidNumericInput
                        : text.invalidNumericValue}
                    </small>
                  )}
                </label>
              );
            })}
            <button className="secondary-button" disabled={busy || hasInvalidExtractedValue} onClick={confirmFields}>{text.confirmFields}</button>
          </div>
        )}
        {manualEntryOpen && (
          <div className="manual-payslip-fields">
            <p className="field-hint">{text.manualPayslipHint}</p>
            {manualPayslipFields.map((field) => {
              const isNumeric = field !== "pay_period";
              const value = manualValues[field];
              const errorKey = `manual:${field}`;
              const invalidCharacter = numericInputErrors[errorKey] ?? false;
              const invalid =
                isNumeric &&
                (invalidCharacter || isInvalidNumericAnswer(value));
              const errorId = `manual-${field}-error`;
              return (
                <label className="field compact-field" key={field}>
                  <span>{payslipFieldLabel(field, text)}</span>
                  <input
                    disabled={busy}
                    type="text"
                    inputMode={isNumeric ? "decimal" : undefined}
                    value={value}
                    aria-invalid={invalid}
                    aria-describedby={invalid ? errorId : undefined}
                    onChange={(event) => {
                      const nextValue = event.target.value;
                      if (isNumeric) {
                        updateNumericInput(errorKey, nextValue, (validValue) =>
                          setManualValues((current) => ({
                            ...current,
                            [field]: validValue,
                          })),
                        );
                      } else {
                        setError("");
                        setManualValues((current) => ({
                          ...current,
                          [field]: nextValue,
                        }));
                      }
                    }}
                  />
                  {invalid && (
                    <small className="field-error" id={errorId} role="alert">
                      {invalidCharacter
                        ? text.invalidNumericInput
                        : text.invalidNumericValue}
                    </small>
                  )}
                </label>
              );
            })}
            <div className="upload-actions">
              <button className="secondary-button" disabled={busy || hasInvalidManualValue} onClick={() => void saveManualPayslip()}>
                {busy ? text.working : text.savePayslipDetails}
              </button>
              <button
                className="secondary-button"
                disabled={busy}
                onClick={() => {
                  setManualEntryOpen(false);
                  clearNumericInputErrors("manual:");
                }}
              >
                {text.cancel}
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="review-section" aria-label={text.reviewAnswers}>
        <div className="eyebrow">{text.reviewAnswers}</div>
        <p className="muted">{text.reviewAnswersHint}</p>
        <dl className="case-facts">
          {fields.map((field) => {
            const value = answers[field.fact] ?? "";
            return (
              <div key={field.fact}>
                <dt>{factLabel(field.fact, text)}</dt>
                <dd>{value === "" ? <span className="muted">—</span> : value}</dd>
              </div>
            );
          })}
        </dl>
        <label className="field optional-claim-field">
          <span>{text.claimedAmount}</span>
          <input
            type="text"
            inputMode="decimal"
            value={answers.claimed_amount ?? ""}
            aria-invalid={invalidClaimedAmount}
            aria-describedby={invalidClaimedAmount ? "claimed-amount-error" : undefined}
            onChange={(event) =>
              updateNumericInput(
                "claimed_amount",
                event.target.value,
                (value) => setAnswer("claimed_amount", value),
              )
            }
          />
          {invalidClaimedAmount && (
            <small className="field-error" id="claimed-amount-error" role="alert">
              {numericInputErrors.claimed_amount
                ? text.invalidNumericInput
                : text.invalidNumericValue}
            </small>
          )}
        </label>
        {!allAnswered && <p className="muted">{text.reviewIncomplete}</p>}
      </div>

      {error && <p className="error-message" role="alert">{error}</p>}
      <button className="primary-button" disabled={busy || !allAnswered || hasInvalidAnswer} onClick={submit}>
        {busy ? text.working : text.submitCase}
      </button>
    </section>
  );
}
