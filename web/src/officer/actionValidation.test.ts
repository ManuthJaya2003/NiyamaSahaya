import { describe, expect, it } from "vitest";

import { parsePriorityScore } from "./actionValidation";

describe("priority override input", () => {
  it.each([
    ["0", 0],
    ["50", 50],
    ["100", 100],
  ])("accepts %s within the allowed range", (input, expected) => {
    expect(parsePriorityScore(input)).toBe(expected);
  });

  it.each(["", "  ", "-1", "101", "50.5", "1e2", "not a number"])(
    "rejects invalid score %s",
    (input) => {
      expect(parsePriorityScore(input)).toBeNull();
    },
  );
});
