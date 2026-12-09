const NUMERIC_INPUT_PATTERN = /^-?\d*\.?\d*$/;
const INTEGER_INPUT_PATTERN = /^\d*$/;

export function isNumericInputAllowed(value: string): boolean {
  return NUMERIC_INPUT_PATTERN.test(value);
}

export function isIntegerInputAllowed(value: string): boolean {
  return INTEGER_INPUT_PATTERN.test(value);
}

export function isInvalidNumericAnswer(value: string, requireInteger = false): boolean {
  if (!value.trim()) return false;
  const number = Number(value);
  return !Number.isFinite(number) || number < 0 || (requireInteger && !Number.isInteger(number));
}
