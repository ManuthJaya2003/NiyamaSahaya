import { describe, expect, it } from "vitest";

import type { IssueType } from "../lib/api";
import { filterCases, maskedContact, sortCasesByPriority, summarizeCases } from "./caseFilters";

const cases = [
  {
    case_id: "ot-0001",
    issue_type: "unpaid_overtime",
    status: "new",
    desk: "wages",
    priority: { score: 40 },
  },
  {
    case_id: "epf-0002",
    issue_type: "unpaid_epf_etf",
    status: "documents_requested",
    desk: "contributions",
    priority: { score: 85 },
  },
  {
    case_id: "term-0003",
    issue_type: "wrongful_termination",
    status: "accepted",
    desk: "termination",
    priority: { score: 85 },
  },
] as const;

describe("officer case filters", () => {
  it("searches case IDs and readable issue names without case sensitivity", () => {
    expect(filterCases(cases, "OT-0001", "all", "all").map((item) => item.case_id)).toEqual([
      "ot-0001",
    ]);
    expect(filterCases(cases, "wrongful termination", "all", "all").map((item) => item.case_id))
      .toEqual(["term-0003"]);
  });

  it("searches translated issue labels", () => {
    const localizedName = (issue: IssueType) =>
      issue === "unpaid_overtime" ? "localized overtime" : "another issue";

    expect(
      filterCases(cases, "LOCALIZED OVERTIME", "all", "all", "all", localizedName).map(
        (item) => item.case_id,
      ),
    ).toEqual(["ot-0001"]);
  });

  it("combines status and desk filters", () => {
    expect(
      filterCases(cases, "", "documents_requested", "contributions").map((item) => item.case_id),
    ).toEqual(["epf-0002"]);
  });

  it("filters high-priority cases at the same threshold used by the queue", () => {
    const thresholdCase = { ...cases[0], case_id: "threshold-0050", priority: { score: 50 } };

    expect(filterCases([...cases, thresholdCase], "", "all", "all", "high").map((item) => item.case_id))
      .toEqual(["epf-0002", "term-0003", "threshold-0050"]);
  });

  it("returns no cases when filters do not match", () => {
    expect(filterCases(cases, "not-found", "all", "all")).toEqual([]);
  });

  it("sorts highest priority first and breaks ties by case ID", () => {
    expect(sortCasesByPriority(cases).map((item) => item.case_id)).toEqual([
      "epf-0002",
      "term-0003",
      "ot-0001",
    ]);
  });

  it("counts queue totals independently of current filters", () => {
    expect(summarizeCases(cases)).toEqual({
      total: 3,
      newCases: 1,
      documentsRequested: 1,
      highPriority: 2,
    });
    expect(summarizeCases([])).toEqual({
      total: 0,
      newCases: 0,
      documentsRequested: 0,
      highPriority: 0,
    });
  });
});

describe("masked worker contact in the queue", () => {
  it("reads the masked NIC and phone the API returned", () => {
    expect(maskedContact({ nic: "**********78", phone: "********67", sector: "shop" })).toEqual({
      nic: "**********78",
      phone: "********67",
    });
  });

  it("reports nothing when the worker did not give contact details", () => {
    expect(maskedContact({ sector: "shop" })).toEqual({ nic: null, phone: null });
    expect(maskedContact({ nic: "   ", phone: 771234567 })).toEqual({ nic: null, phone: null });
    expect(maskedContact({})).toEqual({ nic: null, phone: null });
  });
});
