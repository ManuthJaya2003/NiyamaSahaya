import { describe, expect, it } from "vitest";

import { messages, priorityReasonLabel } from "./i18n";

describe("localized priority reasons", () => {
  it("translates engine-generated reason patterns and preserves their values", () => {
    const reasons = [
      ["Wrongful termination complaint", messages.si.priorityReasonTemplates.wrongfulTermination],
      ["Unpaid amount of 60000.00 is 50,000 or more", "60000.00"],
      ["Unpaid amount of 12500.00 is 10,000 or more", "12500.00"],
      ["Unpaid amount of 120.00", "120.00"],
      ["Unpaid for 3 months", "3"],
      ["Unpaid for 1 month(s)", "1"],
    ] as const;

    for (const [reason, expected] of reasons) {
      expect(priorityReasonLabel(reason, messages.si)).toContain(expected);
    }
    expect(priorityReasonLabel("Automated check could not decide", messages.si))
      .toBe(messages.si.priorityReasonTemplates.review);
  });

  it("leaves unrecognized or user-provided reasons unchanged", () => {
    const reason = "Please bring the attendance records";

    expect(priorityReasonLabel(reason, messages.si)).toBe(reason);
  });
});
