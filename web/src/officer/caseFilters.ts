import type { CaseStatus, Desk, IssueType } from "../lib/api";

export const HIGH_PRIORITY_THRESHOLD = 50;
export type PriorityFilter = "all" | "high";

type FilterableCase = {
  case_id: string;
  issue_type: IssueType;
  status: CaseStatus;
  desk: Desk;
  priority: { score: number };
};

export function filterCases<T extends FilterableCase>(
  cases: readonly T[],
  query: string,
  status: CaseStatus | "all",
  desk: Desk | "all",
  priority: PriorityFilter = "all",
  issueLabel: (issue: IssueType) => string = (issue) => issue.replaceAll("_", " "),
): T[] {
  const search = query.trim().toLowerCase();
  return cases.filter((item) => {
    const matchesSearch =
      !search ||
      item.case_id.toLowerCase().includes(search) ||
      item.issue_type.replaceAll("_", " ").toLowerCase().includes(search) ||
      issueLabel(item.issue_type).toLowerCase().includes(search);
    return (
      matchesSearch &&
      (status === "all" || item.status === status) &&
      (desk === "all" || item.desk === desk) &&
      (priority === "all" || item.priority.score >= HIGH_PRIORITY_THRESHOLD)
    );
  });
}

export function sortCasesByPriority<T extends FilterableCase>(cases: readonly T[]): T[] {
  return [...cases].sort(
    (left, right) =>
      right.priority.score - left.priority.score || left.case_id.localeCompare(right.case_id),
  );
}

export function summarizeCases<T extends FilterableCase>(cases: readonly T[]) {
  return {
    total: cases.length,
    newCases: cases.filter((item) => item.status === "new").length,
    documentsRequested: cases.filter((item) => item.status === "documents_requested").length,
    highPriority: cases.filter((item) => item.priority.score >= HIGH_PRIORITY_THRESHOLD).length,
  };
}

/**
 * Worker contact details for the queue.
 *
 * The API masks NIC and phone numbers before any case leaves the server, so
 * these strings are already masked here; the desk never sees the raw value.
 * The intake does not ask for them, so both are null unless the worker gave one.
 */
export function maskedContact(facts: Record<string, unknown>): {
  nic: string | null;
  phone: string | null;
} {
  const read = (key: string): string | null => {
    const value = facts[key];
    return typeof value === "string" && value.trim() ? value.trim() : null;
  };
  return { nic: read("nic"), phone: read("phone") };
}
