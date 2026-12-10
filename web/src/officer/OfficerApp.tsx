import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchCases, updateCase, type CaseRecord, type CaseStatus, type Desk } from "../lib/api";
import {
  documentTypeLabel,
  factLabel,
  issueTypeLabel,
  payslipFieldLabel,
  priorityReasonLabel,
  type Messages,
} from "../i18n";
import { isIntegerInputAllowed } from "../citizen/answerValidation";
import { parsePriorityScore } from "./actionValidation";
import {
  filterCases,
  HIGH_PRIORITY_THRESHOLD,
  maskedContact,
  sortCasesByPriority,
  summarizeCases,
  type PriorityFilter,
} from "./caseFilters";

interface Props {
  text: Messages;
}

const desks: Desk[] = ["wages", "contributions", "termination", "general"];
const statuses: CaseStatus[] = [
  "new",
  "accepted",
  "documents_requested",
  "rerouted",
  "overridden",
];

function formatFactValue(name: string, value: unknown, text: Messages): string {
  if (typeof value === "boolean") return value ? text.yes : text.no;
  if (value == null) return text.notProvided;
  if (name === "sector") {
    const sectorLabels: Record<string, string> = {
      shop: text.shop,
      office: text.office,
      other: text.otherSector,
    };
    return sectorLabels[String(value)] ?? String(value);
  }
  return String(value);
}

export default function OfficerApp({ text }: Props) {
  const auditActionLabels = {
    accept: text.accept,
    request_documents: text.requestDocs,
    reroute: text.reroute,
    override: text.override,
  };
  const verdictLabels = {
    supported: text.supported,
    not_supported: text.notSupported,
    needs_officer: text.needsOfficer,
  };
  const [cases, setCases] = useState<CaseRecord[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<CaseStatus | "all">("all");
  const [deskFilter, setDeskFilter] = useState<Desk | "all">("all");
  const [priorityFilter, setPriorityFilter] = useState<PriorityFilter>("all");
  const [reason, setReason] = useState("");
  const [newDesk, setNewDesk] = useState<Desk>("general");
  const [newScore, setNewScore] = useState("50");
  const [scoreInputError, setScoreInputError] = useState(false);
  const [reasonError, setReasonError] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const filteredCases = useMemo(
    () => sortCasesByPriority(
      filterCases(
        cases,
        search,
        statusFilter,
        deskFilter,
        priorityFilter,
        (issue) => issueTypeLabel(issue, text),
      ),
    ),
    [cases, search, statusFilter, deskFilter, priorityFilter, text],
  );
  const summary = useMemo(() => summarizeCases(cases), [cases]);
  const selected = filteredCases.find((item) => item.case_id === selectedId);
  const invalidPriorityScore = scoreInputError || parsePriorityScore(newScore) === null;
  const unchangedPriorityScore = selected?.priority.score === parsePriorityScore(newScore);
  const activeFilterCount = [
    search.trim() !== "",
    statusFilter !== "all",
    deskFilter !== "all",
    priorityFilter !== "all",
  ].filter(Boolean).length;

  useEffect(() => {
    setSelectedId((current) =>
      filteredCases.some((item) => item.case_id === current)
        ? current
        : filteredCases[0]?.case_id ?? "",
    );
  }, [filteredCases]);

  useEffect(() => {
    setReason("");
    setReasonError(false);
    setNewDesk("general");
    setNewScore("50");
    setScoreInputError(false);
  }, [selectedId]);

  const refresh = useCallback(async () => {
    setError("");
    try {
      const next = await fetchCases();
      setCases(next);
      setSelectedId((current) => (next.some((item) => item.case_id === current) ? current : next[0]?.case_id ?? ""));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load cases.");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function act(action: "accept" | "request_documents" | "reroute" | "override") {
    if (!selected) return;
    if (!reason.trim()) {
      setReasonError(true);
      setError("");
      return;
    }
    setReasonError(false);
    const priorityScore = action === "override" ? parsePriorityScore(newScore) : null;
    if (action === "override" && priorityScore === null) {
      setError(text.priorityScoreRange);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const updated = await updateCase(selected.case_id, {
        action,
        reason: reason.trim(),
        ...(action === "reroute" ? { new_desk: newDesk } : {}),
        ...(priorityScore !== null ? { new_priority_score: priorityScore } : {}),
      });
      setCases((current) => current.map((item) => item.case_id === updated.case_id ? updated : item));
      setReason("");
      setReasonError(false);
      setNewDesk("general");
      setNewScore("50");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not update the case.");
    } finally {
      setBusy(false);
    }
  }

  function clearFilters() {
    setSearch("");
    setStatusFilter("all");
    setDeskFilter("all");
    setPriorityFilter("all");
  }

  return (
    <section className="officer-layout">
      <header className="section-heading no-print">
        <div>
          <div className="eyebrow">LABOURDESK · {text.officer}</div>
          <h1>{text.queue}</h1>
        </div>
        <button className="secondary-button" onClick={() => void refresh()}>{text.refresh}</button>
      </header>
      {error && <p className="error-message no-print" role="alert">{error}</p>}
      <div className="queue-summary no-print" role="group" aria-label={text.queueSummary}>
        <div><span>{text.totalCases}</span><strong>{summary.total}</strong></div>
        <div><span>{text.newCases}</span><strong>{summary.newCases}</strong></div>
        <div><span>{text.documentsRequested}</span><strong>{summary.documentsRequested}</strong></div>
        <div><span>{text.highPriorityCases}</span><strong>{summary.highPriority}</strong></div>
      </div>
      <div className="case-list-controls no-print">
        <label className="field">
          <span>{text.searchCases}</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <details className="case-filters">
          <summary>
            {text.filters}
            {activeFilterCount > 0 && <span className="filter-count">{activeFilterCount}</span>}
          </summary>
          <div className="case-filter-grid">
            <label className="field">
              <span>{text.filterByStatus}</span>
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value as CaseStatus | "all")}
              >
                <option value="all">{text.caseStatuses.all}</option>
                {statuses.map((status) => (
                  <option value={status} key={status}>{text.caseStatuses[status]}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>{text.filterByDesk}</span>
              <select
                value={deskFilter}
                onChange={(event) => setDeskFilter(event.target.value as Desk | "all")}
              >
                <option value="all">{text.caseDesks.all}</option>
                {desks.map((desk) => (
                  <option value={desk} key={desk}>{text.caseDesks[desk]}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>{text.filterByPriority}</span>
              <select
                value={priorityFilter}
                onChange={(event) => setPriorityFilter(event.target.value as PriorityFilter)}
              >
                <option value="all">{text.allPriorities}</option>
                <option value="high">{text.highPriorityOnly} (≥{HIGH_PRIORITY_THRESHOLD})</option>
              </select>
            </label>
            {activeFilterCount > 0 && (
              <button className="secondary-button clear-queue-filters" onClick={clearFilters}>
                {text.clearFilters}
              </button>
            )}
          </div>
        </details>
      </div>
      <div className={selected ? "officer-grid" : "officer-grid queue-only"}>
        <div className="case-list no-print">
          <div className="case-list-heading">
            <strong>
              {filteredCases.length} {filteredCases.length === 1 ? text.caseShown : text.casesShown}
            </strong>
            <small className="muted">{text.priorityOrder}</small>
          </div>
          {cases.length === 0 && <p className="muted">{text.noCases}</p>}
          {cases.length > 0 && filteredCases.length === 0 && (
            <div className="case-empty-filter">
              <p className="muted">{text.noMatchingCases}</p>
              <button className="secondary-button" onClick={clearFilters}>
                {text.clearFilters}
              </button>
            </div>
          )}
          {filteredCases.map((item) => {
            const contact = maskedContact(item.facts);
            return (
              <button
                className={`case-row ${selectedId === item.case_id ? "selected" : ""}`}
                key={item.case_id}
                onClick={() => setSelectedId(item.case_id)}
              >
                <span className="case-row-top">
                  <strong>{item.case_id}</strong>
                  <span className={`priority-pill ${item.priority.score >= HIGH_PRIORITY_THRESHOLD ? "high" : ""}`}>
                    {text.priority} {item.priority.score}
                  </span>
                </span>
                <span>{issueTypeLabel(item.issue_type, text)}</span>
                <span className="case-row-meta">
                  <span className="status-pill">{text.caseStatuses[item.status]}</span>
                  <span className="muted">{text.desk}: {text.caseDesks[item.desk]}</span>
                </span>
                <span className="case-row-contact">
                  <span className="muted">{text.factLabels.nic}: {contact.nic ?? text.notCollected}</span>
                  <span className="muted">{text.factLabels.phone}: {contact.phone ?? text.notCollected}</span>
                </span>
              </button>
            );
          })}
        </div>

        {selected ? (
          <article className="case-detail">
            <div className="case-detail-heading">
              <div>
                <div className="eyebrow">{text.details}</div>
                <h2>{selected.case_id}</h2>
              </div>
              <span className={`priority-pill ${selected.priority.score >= HIGH_PRIORITY_THRESHOLD ? "high" : ""}`}>
                {text.priority} {selected.priority.score}
              </span>
            </div>
            <button className="secondary-button no-print" onClick={() => window.print()}>
              {text.printCase}
            </button>
            <dl className="case-facts">
              <div><dt>{text.status}</dt><dd>{text.caseStatuses[selected.status]}</dd></div>
              <div><dt>{text.desk}</dt><dd>{text.caseDesks[selected.desk]}</dd></div>
              <div><dt>{text.complaintType}</dt><dd>{issueTypeLabel(selected.issue_type, text)}</dd></div>
              <div><dt>{text.outcome}</dt><dd>{verdictLabels[selected.verdict.result]}</dd></div>
              <div><dt>{text.factLabels.nic}</dt><dd>{maskedContact(selected.facts).nic ?? text.notCollected}</dd></div>
              <div><dt>{text.factLabels.phone}</dt><dd>{maskedContact(selected.facts).phone ?? text.notCollected}</dd></div>
              {selected.calculation.claimed !== null && <div><dt>{text.claimedAmount}</dt><dd>LKR {selected.calculation.claimed.toFixed(2)}</dd></div>}
              {selected.calculation.computed !== null && <div><dt>{text.computedAmount}</dt><dd>LKR {selected.calculation.computed.toFixed(2)}</dd></div>}
              {selected.calculation.gap !== null && <div><dt>{text.unpaidDifference}</dt><dd>LKR {selected.calculation.gap.toFixed(2)}</dd></div>}
              {Object.entries(selected.facts).map(([name, value]) => (
                <div key={name}>
                  <dt>{factLabel(name, text)}</dt>
                  <dd>{formatFactValue(name, value, text)}</dd>
                </div>
              ))}
            </dl>
            {selected.evidence.length > 0 && (
              <div className="notice">
                <strong>{text.evidenceSupplied}</strong>
                {selected.evidence.map((item, index) => (
                  <div key={`${item.type}-${index}`}>
                    <p>
                      {documentTypeLabel(item.type, text)} · {item.confirmed_by_user ? text.workerConfirmed : text.notConfirmed}
                    </p>
                    <ul>
                      {Object.entries(item.fields).map(([name, value]) => (
                        <li key={name}>
                          {payslipFieldLabel(name, text)}: {value == null ? text.notProvided : String(value)}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
            {selected.priority.reasons.length > 0 && (
              <div className="notice"><strong>{text.priorityReasons}</strong><ul>{selected.priority.reasons.map((item) => <li key={item}>{priorityReasonLabel(item, text)}</li>)}</ul></div>
            )}
            {selected.missing_documents.length > 0 && (
              <div className="notice"><strong>{text.missing}</strong><ul>{selected.missing_documents.map((item) => <li key={item}>{documentTypeLabel(item, text)}</li>)}</ul></div>
            )}
            {selected.explanation && <p className="explanation">{selected.explanation}</p>}
            {selected.citations.length > 0 && (
              <div className="notice">
                <strong>{text.citations}</strong>
                <ul>
                  {selected.citations.map((citation) => (
                    <li key={citation.rule_id}>
                      {text.source}: {citation.source_id} · {text.clause}: {citation.clause}
                      {citation.page != null && <> · {text.page}: {citation.page}</>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {selected.audit.length > 0 && (
              <div className="notice">
                <strong>{text.auditHistory}</strong>
                <ol>
                  {[...selected.audit].reverse().map((entry, index) => (
                    <li key={`${entry.action}-${index}`}>
                      <strong>{auditActionLabels[entry.action]}</strong>
                      {entry.created_at && (
                        <> · <time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString()}</time></>
                      )}
                      : {entry.reason}
                      {entry.new_desk && <> · {text.desk}: {text.caseDesks[entry.new_desk]}</>}
                      {entry.new_priority_score != null && (
                        <> · {text.newScore}: {entry.new_priority_score}</>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            )}
            <div className="officer-actions no-print">
              <label className="field">
                <span>{text.reason}</span>
                <textarea
                  disabled={busy}
                  value={reason}
                  aria-invalid={reasonError}
                  aria-describedby={reasonError ? "action-reason-error" : undefined}
                  onChange={(event) => {
                    const value = event.target.value;
                    setReason(value);
                    if (value.trim()) setReasonError(false);
                  }}
                  rows={2}
                  maxLength={500}
                />
                {reasonError && (
                  <small className="field-error" id="action-reason-error" role="alert">
                    {text.reasonRequired}
                  </small>
                )}
              </label>
              <div className="action-buttons">
                <button
                  className="secondary-button"
                  disabled={busy || selected.status === "accepted"}
                  onClick={() => void act("accept")}
                >
                  {text.accept}
                </button>
                <button
                  className="secondary-button"
                  disabled={busy || selected.status === "documents_requested"}
                  onClick={() => void act("request_documents")}
                >
                  {text.requestDocs}
                </button>
              </div>
              <label className="field">
                <span>{text.newDesk}</span>
                <select disabled={busy} value={newDesk} onChange={(event) => setNewDesk(event.target.value as Desk)}>
                  {desks.map((desk) => <option value={desk} key={desk}>{text.caseDesks[desk]}</option>)}
                </select>
              </label>
              <button
                className="secondary-button"
                disabled={busy || selected.desk === newDesk}
                onClick={() => void act("reroute")}
              >
                {text.reroute}
              </button>
              <label className="field">
                <span>{text.newScore}</span>
                <input
                  disabled={busy}
                  type="text"
                  inputMode="numeric"
                  value={newScore}
                  aria-invalid={invalidPriorityScore}
                  aria-describedby={invalidPriorityScore ? "priority-score-error" : undefined}
                  onChange={(event) => {
                    const value = event.target.value;
                    setError("");
                    if (!isIntegerInputAllowed(value)) {
                      setScoreInputError(true);
                      return;
                    }
                    setScoreInputError(false);
                    setNewScore(value);
                  }}
                />
                {invalidPriorityScore && (
                  <small className="field-error" id="priority-score-error" role="alert">
                    {text.priorityScoreRange}
                  </small>
                )}
              </label>
              <button
                className="secondary-button"
                disabled={busy || invalidPriorityScore || unchangedPriorityScore}
                onClick={() => void act("override")}
              >
                {text.override}
              </button>
            </div>
          </article>
        ) : null}
      </div>
    </section>
  );
}
