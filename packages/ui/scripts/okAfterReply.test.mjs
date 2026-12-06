import assert from "node:assert/strict";
import { test } from "node:test";

import { dropAllOks, dropOk, hasOk, keepOk, takeOk } from "../src/lib/okAfterReply.ts";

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

test("closing the chat drops every kept yes", () => {
  keepOk(10);
  keepOk(11);
  dropAllOks();
  assert.equal(hasOk(10), false);
  assert.equal(takeOk(11), null);
});

test("only the chat's own copies of a card take or send a kept yes", async () => {
  const { readFile } = await import("node:fs/promises");
  const read = (path) => readFile(new URL(`../src/${path}`, import.meta.url), "utf8");
  const card = await read("components/ChatHeldActionCard.tsx");
  // Home shows the same card with neither lockApprove nor onApprove: it
  // never starts out kept and never sends one.
  assert.match(card, /const inChat = lockApprove \|\| onApprove !== undefined;/);
  assert.match(card, /useState\(\(\) => inChat && hasOk\(id\)\)/);
  assert.match(card, /const sendKept = kept && onApprove !== undefined && /);
  // The chat drops them when it closes.
  assert.match(await read("components/Chat.tsx"), /useEffect\(\(\) => dropAllOks, \[\]\)/);
});
