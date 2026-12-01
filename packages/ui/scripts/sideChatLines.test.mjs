import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { LEAD_NAMES, leadNameOf, lineAfterTitle, newestLines, showsAsCard } from "../src/lib/sideChatLines.ts";

test("the lead names match the backend's LEADS", () => {
  const py = readFileSync(new URL("../../core/openexecutive/memory/side_chats.py", import.meta.url), "utf8");
  const block = py.match(/^LEADS: dict\[str, str\] = \{([\s\S]*?)^\}/m);
  assert.ok(block, "LEADS not found in side_chats.py");
  const leads = Object.fromEntries([...block[1].matchAll(/"([^"]+)":\s*"([^"]+)"/g)].map((m) => [m[1], m[2]]));
  assert.deepEqual(LEAD_NAMES, leads);
});

test("a key names its lead; anything else is the Executive", () => {
  assert.equal(leadNameOf("gc"), "Legal");
  assert.equal(leadNameOf(""), "");
  assert.equal(leadNameOf(undefined), "");
  assert.equal(leadNameOf("toString"), "");
});

test("a line drops the lead and title it starts with", () => {
  const move = { lead_name: "Finance", title: "Move" };
  assert.equal(lineAfterTitle("Finance: Move: Atlas $3,850 fits", move), "Atlas $3,850 fits");
  assert.equal(lineAfterTitle("Move: Two options", { lead_name: "", title: "Move" }), "Two options");
  assert.equal(lineAfterTitle("Passed to Move: book Atlas", move), "Passed to Move: book Atlas");
  assert.equal(lineAfterTitle("Finance: Move: done", undefined), "Finance: Move: done");
});

test("only the newest done or needs-you line about a side chat is a card", () => {
  const msgs = [
    { content: "Finance started Move", note: { side_chat: "m", status: "working" } },
    { content: "Finance: Move: Waiting on you", note: { side_chat: "m", status: "needs_you" } },
    { content: "hi" },
    { content: "Started Flights", note: { side_chat: "f", status: "working" } },
    { content: "Finance: Move: Done", note: { side_chat: "m", status: "done" } },
  ];
  const newest = newestLines(msgs);
  assert.deepEqual([...newest.entries()], [["m", 4], ["f", 3]]);
  const cards = msgs.map((m, i) => (m.note ? showsAsCard(m.note.status, true, newest.get(m.note.side_chat) === i) : false));
  assert.deepEqual(cards, [false, false, false, false, true]);
  // A side chat the main chat no longer lists stays a row.
  assert.equal(showsAsCard("done", false, true), false);
});
