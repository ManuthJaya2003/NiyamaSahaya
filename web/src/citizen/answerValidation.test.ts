import { describe, expect, it } from "vitest";

import {
  isIntegerInputAllowed,
  isInvalidNumericAnswer,
  isNumericInputAllowed,
} from "./answerValidation";

describe("numeric input character validation", () => {
  it("allows numeric syntax and rejects letters or extra punctuation", () => {
    expect(isNumericInputAllowed("")).toBe(true);
    expect(isNumericInputAllowed("-12.5")).toBe(true);
    expect(isNumericInputAllowed("1e3")).toBe(false);
    expect(isNumericInputAllowed("12abc")).toBe(false);
    expect(isNumericInputAllowed("1.2.3")).toBe(false);
  });
});

describe("integer input character validation", () => {
  it("allows digits only", () => {
    expect(isIntegerInputAllowed("")).toBe(true);
    expect(isIntegerInputAllowed("100")).toBe(true);
    expect(isIntegerInputAllowed("1.5")).toBe(false);
    expect(isIntegerInputAllowed("-1")).toBe(false);
    expect(isIntegerInputAllowed("1e2")).toBe(false);
  });
});

describe("numeric intake answer validation", () => {
  it("rejects negative values and permits empty optional values", () => {
    expect(isInvalidNumericAnswer("-89999")).toBe(true);
    expect(isInvalidNumericAnswer("")).toBe(false);
    expect(isInvalidNumericAnswer("0")).toBe(false);
  });

  it("requires whole numbers only for month counts", () => {
    expect(isInvalidNumericAnswer("1.5", true)).toBe(true);
    expect(isInvalidNumericAnswer("3", true)).toBe(false);
    expect(isInvalidNumericAnswer("1.5")).toBe(false);
  });
});
