import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { LEAD_NAMES, leadNameOf } from "../src/lib/sideChatLeads.ts";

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
