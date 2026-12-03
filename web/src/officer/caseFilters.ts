import type { CaseStatus, Desk, IssueType } from "../lib/api";

type FilterableCase = {
  case_id: string;
  issue_type: IssueType;
  status: CaseStatus;
  desk: Desk;
};

export function filterCases<T extends FilterableCase>(
  cases: readonly T[],
  query: string,
  status: CaseStatus | "all",
  desk: Desk | "all",
): T[] {
  const search = query.trim().toLowerCase();
  return cases.filter((item) => {
    const matchesSearch =
      !search ||
      item.case_id.toLowerCase().includes(search) ||
      item.issue_type.replaceAll("_", " ").toLowerCase().includes(search);
    return (
      matchesSearch &&
      (status === "all" || item.status === status) &&
      (desk === "all" || item.desk === desk)
    );
  });
}
