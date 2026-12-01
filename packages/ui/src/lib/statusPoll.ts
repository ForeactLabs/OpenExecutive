// When an open page asks the API for the Executive's status
// (components/executive/ExecutiveStatusContext.tsx). Every open page used to
// ask every 30 seconds, hidden or not, so one person with a few tabs and a
// phone kept the server busy all day. Now a page asks only while it is
// visible, and the pages in one browser share each answer, so the browser
// asks about once per interval however many tabs are open.

/** How fresh the shown status must be: older than this, a visible page asks. */
export const STATUS_POLL_MS = 30_000;
/** How often a page looks at whether it should ask. Looking costs nothing;
 *  only an actual ask reaches the server. */
export const STATUS_TICK_MS = 5_000;
/** A page coming back into view asks unless an answer is newer than this, so
 *  the focus and visibility events that fire together ask once. */
export const STATUS_RETURN_MS = 2_000;

/** Whether a page should ask now: never while hidden, and only once the
 *  newest answer it has (its own or one another tab shared) is `freshMs` old. */
export function shouldAskStatus(
  hidden: boolean,
  now: number,
  lastAnswerAt: number,
  freshMs: number = STATUS_POLL_MS,
): boolean {
  if (hidden) return false;
  // A time ahead of now means the clock was set back: ask rather than wait
  // for it to catch up.
  if (now < lastAnswerAt) return true;
  return now - lastAnswerAt >= freshMs;
}

/** The channel the tabs of one signed-in person share answers on. The status
 *  says whether that viewer may resume, so a different person signed in
 *  later in the same browser never reads it. Null without a person. */
export function statusChannelName(viewer: string | null | undefined): string | null {
  const who = (viewer ?? "").trim().toLowerCase();
  return who ? `oe-executive-status:${who}` : null;
}

/** What a tab shares: the status, and how current it is (when its read was
 *  sent, or when the pause or resume that returned it finished). */
export interface SharedStatus<T> {
  status: T;
  asOf: number;
}

export function shareStatus<T>(status: T, asOf: number): SharedStatus<T> {
  return { status, asOf };
}

/** A shared answer, or null for anything that is not one. */
export function readSharedStatus<T extends { paused: boolean }>(data: unknown): SharedStatus<T> | null {
  if (!data || typeof data !== "object") return null;
  const { status, asOf } = data as { status?: unknown; asOf?: unknown };
  if (!status || typeof status !== "object") return null;
  if (typeof (status as { paused?: unknown }).paused !== "boolean") return null;
  if (typeof asOf !== "number" || !Number.isFinite(asOf)) return null;
  return { status: status as T, asOf };
}

/** Whether an answer as of `asOf` may replace one shown as of `shownAsOf`.
 *  A read sent before a pause or resume finished may have seen the old
 *  state, so it never replaces the result shown after it. */
export function isAtLeastAsNew(asOf: number, shownAsOf: number): boolean {
  // A real race is well under a second. An answer an interval or more "older"
  // means a clock was set back, and refusing it would freeze the tab.
  return asOf >= shownAsOf || shownAsOf - asOf >= STATUS_POLL_MS;
}

/** Milliseconds for ordering reads: steady within a tab even if the system
 *  clock is changed, and on the same scale across a browser's tabs. */
export function statusClock(): number {
  if (typeof performance !== "undefined" && Number.isFinite(performance.timeOrigin)) {
    return performance.timeOrigin + performance.now();
  }
  return Date.now();
}

/** The moment the interval counts from: the newest answer, or this tab's own
 *  last ask if that is newer. A failed ask leaves the answer old, so counting
 *  from it alone would ask again on every tick for as long as the API is down. */
export function lastAskedOrAnswered(lastAnswerAt: number, lastAskAt: number): number {
  return Math.max(lastAnswerAt, lastAskAt);
}
