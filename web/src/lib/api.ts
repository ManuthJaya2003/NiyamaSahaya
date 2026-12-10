export type Language = "en" | "si" | "ta";
export type IssueType =
  | "unpaid_epf_etf"
  | "unpaid_overtime"
  | "wrongful_termination"
  | "unknown";
export type Desk = "wages" | "contributions" | "termination" | "general";
export type CaseStatus =
  | "new"
  | "accepted"
  | "documents_requested"
  | "rerouted"
  | "overridden";

export interface NextQuestion {
  rule_id: string | null;
  fact: string | null;
  question: { fact: string | null; en: string; si: string; ta: string } | null;
  done: boolean;
}

export interface ExtractedField {
  name: string;
  value: string | number | null;
  confidence: number;
  needs_review: boolean;
}

export interface DocumentExtraction {
  document_type: string;
  fields: ExtractedField[];
}

export interface CaseRecord {
  case_id: string;
  language: Language;
  issue_type: IssueType;
  facts: Record<string, unknown>;
  evidence: Array<{
    type: string;
    fields: Record<string, string | number | null>;
    confirmed_by_user: boolean;
  }>;
  verdict: { result: "supported" | "not_supported" | "needs_officer"; rule_ids: string[] };
  citations: Array<{ rule_id: string; source_id: string; clause: string; page: number | null }>;
  calculation: { claimed: number | null; computed: number | null; gap: number | null };
  missing_documents: string[];
  priority: { score: number; reasons: string[] };
  desk: Desk;
  status: CaseStatus;
  explanation: string | null;
  audit: Array<{
    action: "accept" | "request_documents" | "reroute" | "override";
    reason: string;
    new_desk?: Desk | null;
    new_priority_score?: number | null;
    created_at: string | null;
  }>;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("You appear to be offline. Reconnect and try again.");
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : "The request could not be completed.";
    throw new Error(detail);
  }
  return body as T;
}

function jsonBody(value: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}

export function createSession(language: Language, issueType: IssueType) {
  return request<{
    session_id: string;
    language: Language;
    issue_type: IssueType;
    next_question: NextQuestion;
  }>(
    "/api/sessions",
    jsonBody({ language, consent: true, issue_type: issueType }),
  );
}

export function submitAnswer(sessionId: string, fact: string, value: unknown) {
  return request<{ facts: Record<string, unknown>; next_question: NextQuestion }>(
    `/api/sessions/${encodeURIComponent(sessionId)}/answers`,
    jsonBody({ fact, value }),
  );
}

export function extractPayslip(sessionId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<DocumentExtraction>(
    `/api/sessions/${encodeURIComponent(sessionId)}/documents`,
    { method: "POST", body: form },
  );
}

export function confirmPayslipFields(
  sessionId: string,
  fields: Record<string, string | number | null>,
) {
  const form = new FormData();
  form.append("corrections", JSON.stringify(fields));
  return request<DocumentExtraction>(
    `/api/sessions/${encodeURIComponent(sessionId)}/documents`,
    { method: "POST", body: form },
  );
}

export function submitSession(sessionId: string, issueType: IssueType) {
  return request<{ case: CaseRecord }>(
    `/api/sessions/${encodeURIComponent(sessionId)}/submit`,
    jsonBody({ issue_type: issueType }),
  );
}

export function createLiveToken(language: Language) {
  return request<{ token: string; expires_at: string; model: string }>(
    "/api/live-token",
    jsonBody({ language }),
  );
}

export interface VoiceClip {
  transcript: string;
  facts: Array<{ fact: string; value: string | number | boolean }>;
}

/** Fallback for when the live conversation is unavailable: one recorded clip. */
export function uploadVoiceClip(sessionId: string, clip: Blob) {
  const form = new FormData();
  form.append("file", clip, "recording.webm");
  return request<VoiceClip>(
    `/api/sessions/${encodeURIComponent(sessionId)}/voice`,
    { method: "POST", body: form },
  );
}

export function fetchCases() {
  return request<CaseRecord[]>("/api/cases");
}

export function updateCase(
  caseId: string,
  update: {
    action: "accept" | "request_documents" | "reroute" | "override";
    reason: string;
    new_desk?: Desk;
    new_priority_score?: number;
  },
) {
  return request<CaseRecord>(`/api/cases/${encodeURIComponent(caseId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(update),
  });
}
