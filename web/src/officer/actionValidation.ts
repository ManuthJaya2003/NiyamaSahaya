export function parsePriorityScore(value: string): number | null {
  const trimmed = value.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const score = Number(trimmed);
  return Number.isInteger(score) && score >= 0 && score <= 100 ? score : null;
}
