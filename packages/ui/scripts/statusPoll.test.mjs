// When an open page asks for the Executive's status (lib/statusPoll.ts).
import assert from "node:assert/strict";
import test from "node:test";

import {
  lastAskedOrAnswered,
  readSharedStatus,
  shouldAskStatus,
  STATUS_POLL_MS,
  STATUS_RETURN_MS,
  STATUS_TICK_MS,
  statusChannelName,
} from "../src/lib/statusPoll.ts";

test("a hidden page never asks, however old its answer", () => {
  assert.equal(shouldAskStatus(true, 1_000_000, 0), false);
  assert.equal(shouldAskStatus(true, 1_000_000, 0, STATUS_RETURN_MS), false);
});

test("a visible page asks once its newest answer is an interval old", () => {
  const now = 1_000_000;
  assert.equal(shouldAskStatus(false, now, now - STATUS_POLL_MS + 1), false);
  assert.equal(shouldAskStatus(false, now, now - STATUS_POLL_MS), true);
  // A page that has no answer yet asks.
  assert.equal(shouldAskStatus(false, now, 0), true);
});

test("an answer another tab shared counts, so one browser asks about once an interval", () => {
  // Three visible tabs tick every STATUS_TICK_MS at different moments; each
  // answer is shared with all of them at once.
  let lastAnswerAt = 0;
  let asks = 0;
  const offsets = [0, 1_700, 3_300];
  const end = 10 * 60_000;
  for (let t = 0; t <= end; t += 100) {
    for (const off of offsets) {
      if ((t - off) % STATUS_TICK_MS !== 0 || t < off) continue;
      if (shouldAskStatus(false, t, lastAnswerAt)) {
        asks += 1;
        lastAnswerAt = t;
      }
    }
  }
  // Ten minutes at one ask per 30 seconds is 20; three unshared tabs would be 60.
  assert.ok(asks >= 18 && asks <= 21, `asked ${asks} times`);
});

test("coming back into view asks unless an answer just arrived", () => {
  const now = 1_000_000;
  assert.equal(shouldAskStatus(false, now, now - 10_000, STATUS_RETURN_MS), true);
  assert.equal(shouldAskStatus(false, now, now - 500, STATUS_RETURN_MS), false);
});

test("tabs share answers only with the same person", () => {
  assert.equal(statusChannelName("Ann@Example.com"), statusChannelName(" ann@example.com "));
  assert.notEqual(statusChannelName("ann@example.com"), statusChannelName("bob@example.com"));
  assert.equal(statusChannelName(""), null);
  assert.equal(statusChannelName(null), null);
  assert.equal(statusChannelName(undefined), null);
});

test("only a status-shaped message is taken as a shared answer", () => {
  const status = { paused: false, paused_at: null, paused_by: null, reason: null, held_actions: 0, can_resume: true };
  assert.deepEqual(readSharedStatus({ status }), status);
  assert.equal(readSharedStatus(null), null);
  assert.equal(readSharedStatus("hi"), null);
  assert.equal(readSharedStatus({}), null);
  assert.equal(readSharedStatus({ status: { paused: "no" } }), null);
});

test("a failed ask waits a full interval before the next one", () => {
  // The API is down for two minutes: every ask fails, so no answer arrives.
  const lastAnswerAt = 0;
  let lastAskAt = 0;
  let asks = 0;
  for (let t = 60_000; t <= 180_000; t += STATUS_TICK_MS) {
    if (shouldAskStatus(false, t, lastAskedOrAnswered(lastAnswerAt, lastAskAt))) {
      asks += 1;
      lastAskAt = t;
    }
  }
  // Two minutes at one ask per 30 seconds, not one every 5-second tick.
  assert.equal(asks, 5);
});
