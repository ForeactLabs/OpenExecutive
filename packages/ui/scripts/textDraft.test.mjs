import assert from "node:assert/strict";
import test from "node:test";
import { changedSentences, textParts } from "../src/lib/textDraft.ts";

test("textParts reads who, the words and what they wrote, numbered or not", () => {
  const parts = textParts([
    { field: "They wrote", value: "Is mine in it?" },
    { field: "To", value: "Curt Floener" },
    { field: "Message", value: "Yes, it is." },
  ]);
  assert.deepEqual(parts, { quotes: [{ field: "They wrote", value: "Is mine in it?" }], to: "Curt Floener", message: "Yes, it is." });
  assert.equal(textParts([{ field: "1. To", value: "Dana" }]).to, "Dana");
  assert.equal(textParts([]).message, "");
});

test("changedSentences marks only what a change wrote", () => {
  assert.deepEqual(changedSentences("Hi. See you at 5.", "Hi. See you at 6."), ["See you at 6."]);
  assert.deepEqual(changedSentences("Same.", "Same."), []);
});
