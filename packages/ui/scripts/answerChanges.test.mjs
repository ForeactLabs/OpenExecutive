import assert from "node:assert/strict";
import test from "node:test";
import { ADDED_HREF, changesMarkdown } from "../src/lib/answerChanges.ts";

const added = (t) => `[${t}](${ADDED_HREF})`;

test("changed words are crossed out next to the new ones", () => {
  assert.equal(
    changesMarkdown(
      "Delivery is set for the 14th. The total is $13,800 with the discount.",
      "Delivery is set for the 18th. The total is $14,200 with the discount.",
    ),
    `Delivery is set for the ~~14th.~~ ${added("18th.")} The total is ~~$13,800~~ ${added("$14,200")} with the discount.`,
  );
});

test("an unchanged answer comes back as it is", () => {
  assert.equal(changesMarkdown("Same words here.", "Same words here."), "Same words here.");
});

test("a list item keeps its dash outside the marks", () => {
  const out = changesMarkdown(
    "Plan:\n- call Dana\n- send the quote\n- book the van",
    "Plan:\n- call Dana\n- email the contract\n- book the van",
  );
  assert.match(out, /\n- ~~send~~ \[email\]\(#oe-added\) the ~~quote~~ \[contract\]\(#oe-added\)\n/);
  assert.match(out, /\n- call Dana\n/);
});

test("a mostly new answer shows the first one crossed out above it", () => {
  const out = changesMarkdown(
    "Dana hasn't replied yet.\n\n- I'll check again later",
    "She accepts the Lakeview quote at $14,200 if delivery moves to the 18th.",
  );
  assert.equal(
    out,
    "~~Dana hasn't replied yet.~~\n\n- ~~I'll check again later~~\n\nShe accepts the Lakeview quote at $14,200 if delivery moves to the 18th.",
  );
});

test("added text with its own link is left unmarked, never a link in a link", () => {
  const out = changesMarkdown("See the old page now please.", "See the [new page](https://x.example) now please.");
  assert.ok(!out.includes(`](https://x.example)](${ADDED_HREF})`));
  assert.match(out, /~~old page~~/);
});

test("a long run of blank space is fast", () => {
  const start = Date.now();
  changesMarkdown("First." + " ".repeat(100_000), "Second." + "\n".repeat(100_000) + "x");
  assert.ok(Date.now() - start < 1000);
});

test("a change inside bold is marked inside it, the bold left whole", () => {
  assert.equal(
    changesMarkdown(
      "The **total is $13,800** with the discount and more words here.",
      "The **total is $14,200** with the discount and more words here.",
    ),
    `The **total is ~~$13,800~~ ${added("$14,200")}** with the discount and more words here.`,
  );
});

test("a changed code word is crossed out and added whole", () => {
  const out = changesMarkdown("Run `old` now, then wait a bit more.", "Run `new` now, then wait a bit more.");
  assert.equal(out, `Run ~~\`old\`~~ ${added("`new`")} now, then wait a bit more.`);
});

test("a word only made bold is shown bold, with no marks", () => {
  const out = changesMarkdown("Pay the total of the invoice by Friday please.", "Pay the **total** of the invoice by Friday please.");
  assert.equal(out, "Pay the **total** of the invoice by Friday please.");
});

test("nothing is marked inside a code block: the new block shows as it is", () => {
  const before = "Install it with this one command:\n```\nnpm install foo --save\n```\nThen restart the server.";
  const after = "Install it with this one command:\n```\nnpm install bar --save\n```\nThen restart the server.";
  const out = changesMarkdown(before, after);
  assert.ok(out.includes("```\nnpm install bar --save\n```"));
  assert.ok(!out.includes("~~"));
  assert.ok(!out.includes("foo"));
});

test("a code span is crossed out and added whole, never split", () => {
  const out = changesMarkdown("Then run `make test now` and wait for it.", "Then run `make check now` and wait for it.");
  assert.equal(out, `Then run ~~\`make test now\`~~ ${added("`make check now`")} and wait for it.`);
});

test("a mostly new answer leaves the old code block out of the crossed-out part", () => {
  const out = changesMarkdown("Old way:\n```\nrm -rf build\n```", "Use the cleaner script from the repo instead, it is safer and faster today.");
  assert.equal(out, "~~Old way:~~\n\nUse the cleaner script from the repo instead, it is safer and faster today.");
});

test("a link taken out is crossed-out words, never still a link", () => {
  assert.equal(
    changesMarkdown("See [the docs](https://a.example) now for the details.", "See [the docs](https://b.example) now for the details."),
    "See ~~the docs~~ [the docs](https://b.example) now for the details.",
  );
  assert.equal(
    changesMarkdown("See [old page](https://x) now please, it has more.", "See [new page](https://x) now please, it has more."),
    "See ~~old page~~ [new page](https://x) now please, it has more.",
  );
});

test("bold or italic taken away leaves no stray marks", () => {
  assert.equal(
    changesMarkdown(
      "Pay the **total of the invoice** by Friday please, thanks again.",
      "Pay the total of the invoice by Friday please, thanks again.",
    ),
    "Pay the total of the invoice by Friday please, thanks again.",
  );
  assert.equal(
    changesMarkdown(
      "Ship it *soon* to the Lakeview site and call Dana after lunch today.",
      "Ship it soon to the Lakeview site and call Dana after lunch today.",
    ),
    "Ship it soon to the Lakeview site and call Dana after lunch today.",
  );
  assert.equal(
    changesMarkdown(
      "The **total is $13,800** with the discount and more words here.",
      "The total is $14,200 with the discount and more words here.",
    ),
    `The total is ~~$13,800~~ ${added("$14,200")} with the discount and more words here.`,
  );
});
