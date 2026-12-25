import assert from "node:assert/strict";
import test from "node:test";

import { isoDate } from "../src/lib/isoDate.ts";

const label = (iso) => isoDate(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });

test("a day without a time is the same day in every time zone", () => {
  const before = process.env.TZ;
  try {
    for (const tz of ["America/Los_Angeles", "UTC", "Pacific/Auckland"]) {
      process.env.TZ = tz;
      assert.equal(label("2026-12-25"), "Dec 25", tz);
    }
  } finally {
    if (before === undefined) delete process.env.TZ;
    else process.env.TZ = before;
  }
});

test("a time keeps its own zone, and what isn't a date stays invalid", () => {
  assert.equal(isoDate("2026-12-25T03:00:00Z").getTime(), Date.UTC(2026, 11, 25, 3));
  assert.ok(Number.isNaN(isoDate("not a date").getTime()));
});
