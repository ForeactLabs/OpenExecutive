import assert from "node:assert/strict";
import { test } from "node:test";

import { dropOk, hasOk, keepOk, takeOk } from "../src/lib/okAfterReply.ts";

test("a yes pressed while the reply runs is kept until the reply ends", () => {
  keepOk(7);
  assert.equal(hasOk(7), true);
  assert.deepEqual(takeOk(7), {});
  // Taken once: the second copy of the card has nothing to send.
  assert.equal(takeOk(7), null);
  assert.equal(hasOk(7), false);
});

test("an edited yes keeps what was changed", () => {
  keepOk(8, { input: { title: "Tax bills" } });
  assert.deepEqual(takeOk(8), { input: { title: "Tax bills" } });
});

test("Skip drops a kept yes", () => {
  keepOk(9);
  dropOk(9);
  assert.equal(takeOk(9), null);
});
