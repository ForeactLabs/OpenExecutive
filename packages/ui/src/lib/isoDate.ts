// A date from the API as a Date. No imports, so `npm test` runs it under
// --experimental-strip-types (scripts/isoDate.test.mjs).

/** A day without a time ("2026-12-25") is that day here; Date alone reads it as midnight UTC, the evening before in the Americas. */
export function isoDate(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T12:00:00` : iso);
}
