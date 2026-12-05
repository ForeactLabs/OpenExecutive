/**
 * What an answer changed when the Executive wrote it again after a second
 * look (`second_look`), marked inside the new answer: removed words crossed
 * out (`~~…~~`), added words as a link to ADDED_HREF that the chat draws as
 * a highlight. Markdown in, Markdown out, so lists and bold still render.
 *
 * When most of it changed, word-by-word marks would be a jumble: the first
 * answer shows crossed out once, above the new one.
 */

/** The href an added run links to; the chat draws it as a highlight. */
export const ADDED_HREF = "#oe-added";

/** Above this share of changed words the answer counts as rewritten. */
export const REWRITTEN_SHARE = 0.6;

// Word pairs compared at most (the table's size); past it, rewritten.
const MAX_CELLS = 2_500_000;
// Longer than this, either answer is shown as rewritten without comparing.
const MAX_CHARS = 60_000;

// What starts a Markdown line and must stay outside a mark: a heading, a
// list item or a quote.
const LINE_MARKER = /^(\s*(?:#{1,6}|[-*+]|\d+[.)]|>)\s+)/;

interface Word {
  // The blank space before the word, as it stood.
  space: string;
  word: string;
}

type Kind = "same" | "del" | "ins";

interface Op extends Word {
  kind: Kind;
}

// Bold and italic marks at a word's edges: their own words, so a changed
// word inside **bold** is marked inside it and the bold stays whole.
const EDGES = /^([*_]*)([\s\S]*?)([*_]*)$/;

function words(text: string): Word[] {
  // Each word, with the space since the last one: one pass, no backtracking.
  // A fenced code block, a `code` span or a [link](…) is one word: nothing
  // is ever marked inside code, where a mark would show as its own
  // characters, or split across a link.
  const out: Word[] = [];
  const re = /(?<![^\n])(`{3,}|~{3,})[^\n]*\n[\s\S]*?\n\1[ \t]*(?=\n|$)|`[^`\n]+`|!?\[[^\]\n]*\]\([^)\s]*\)|\S+/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    let space = text.slice(last, m.index);
    last = m.index + m[0].length;
    const edges = m[1] ? null : EDGES.exec(m[0]);
    const parts = edges && edges[2] ? [edges[1] ?? "", edges[2], edges[3] ?? ""] : [m[0]];
    for (const part of parts) {
      if (!part) continue;
      out.push({ space, word: part });
      space = "";
    }
  }
  return out;
}

function diff(a: Word[], b: Word[]): Op[] | null {
  const n = a.length;
  const m = b.length;
  if (n * m > MAX_CELLS) return null;
  const aw = a.map((x) => x.word);
  const bw = b.map((x) => x.word);
  // lcs[i * w + j]: longest common run of a[i:] and b[j:], one flat table.
  const w = m + 1;
  const lcs = new Uint32Array((n + 1) * w);
  const at = (i: number, j: number): number => lcs[i * w + j] ?? 0;
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i * w + j] = aw[i] === bw[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }
  const ops: Op[] = [];
  const push = (kind: Kind, x: Word | undefined) => {
    if (x) ops.push({ kind, space: x.space, word: x.word });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (aw[i] === bw[j]) {
      push("same", b[j]);
      i++;
      j++;
    } else if (at(i + 1, j) >= at(i, j + 1)) {
      push("del", a[i++]);
    } else {
      push("ins", b[j++]);
    }
  }
  while (i < n) push("del", a[i++]);
  while (j < m) push("ins", b[j++]);
  return ops;
}

/** A run of removed or added words, marked; a line's own marker (a list
 * dash, a heading's #) stays outside. */
function mark(kind: "del" | "ins", text: string, lineStart: boolean): string {
  let lead = "";
  let body = text;
  if (lineStart) {
    const marker = LINE_MARKER.exec(body);
    if (marker?.[1]) {
      lead = marker[1];
      body = body.slice(lead.length);
    }
  }
  // Bold and italic marks at the run's edges stay outside it too. Taken
  // out, they are gone from the new answer, so they go here as well.
  const edges = EDGES.exec(body);
  const open = kind === "del" ? "" : (edges?.[1] ?? "");
  const close = kind === "del" ? "" : (edges?.[3] ?? "");
  body = edges?.[2] ?? body;
  if (!body) return lead + open + close;
  return lead + open + markBody(kind, body) + close;
}

// A run that is a fenced code block.
const FENCE = /^(`{3,}|~{3,})/;

function markBody(kind: "del" | "ins", body: string): string {
  // A changed code block: the new one shows as it is, the old one goes.
  if (FENCE.test(body)) return kind === "ins" ? body : "";
  if (kind === "del") {
    // Taken out, a link is only its words (never still a live link), and a
    // bracket a split link left behind goes.
    const words = body.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[[\]]/g, "");
    // Text already holding ~~ can't be crossed out again: left as it is.
    return words.includes("~~") ? words : `~~${words}~~`;
  }
  // A run with its own link can't sit inside a link: left plain.
  return /[[\]]/.test(body) ? body : `[${body}](${ADDED_HREF})`;
}

/** The whole first answer, crossed out line by line. */
function crossedOut(text: string): string {
  // Its code blocks are left out: crossing out inside one shows as marks.
  const out: string[] = [];
  let fence = "";
  for (const line of text.split("\n")) {
    const open = FENCE.exec(line)?.[1];
    if (fence) {
      if (line.trim() === fence || (open && line.startsWith(fence))) fence = "";
      continue;
    }
    if (open) {
      fence = open;
      continue;
    }
    out.push(line.trim() ? mark("del", line, true) : line);
  }
  return out.join("\n").trim();
}

/** The new answer with what changed from ``before`` marked in it. */
export function changesMarkdown(before: string, after: string): string {
  const long = before.length > MAX_CHARS || after.length > MAX_CHARS;
  const a = long ? [] : words(before);
  const b = long ? [] : words(after);
  const ops = long ? null : diff(a, b);
  const changed = ops ? ops.filter((o) => o.kind !== "same").length : a.length + b.length;
  if (!ops || changed / Math.max(1, a.length + b.length) > REWRITTEN_SHARE) {
    const old = crossedOut(before.trim());
    return old ? `${old}\n\n${after}` : after;
  }
  let out = "";
  let k = 0;
  while (k < ops.length) {
    const op = ops[k];
    if (!op) break;
    const lineStart = k === 0 || op.space.includes("\n");
    if (op.kind === "same") {
      out += op.space + op.word;
      k++;
      continue;
    }
    // One run: the same kind, on one line.
    let run = op.word;
    let end = k + 1;
    for (let next = ops[end]; next && next.kind === op.kind && !next.space.includes("\n"); next = ops[++end]) {
      run += next.space + next.word;
    }
    // Taken-out words and the ones put in their place, apart.
    const gap = op.kind === "ins" && !op.space && ops[k - 1]?.kind === "del" ? " " : op.space;
    const marked = mark(op.kind, run, lineStart);
    // Only a taken-out bold or italic mark: nothing to show, no space either.
    if (marked) out += gap + marked;
    k = end;
  }
  // Blank space after the last word, as the new answer has it.
  return out + after.slice(after.trimEnd().length);
}
