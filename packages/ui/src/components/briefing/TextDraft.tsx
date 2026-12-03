"use client";

// A waiting text's words on its card, the way an email draft's show: what
// they wrote (and anything newer), who it goes to, the reply as a text
// bubble with the sentences a change just wrote lightly marked, and "Edit
// the words myself". The card's own talk (tone taps, "Tell me what to
// change…", Undo) and buttons sit under it (StepTalk).

import { useEffect, useRef, useState } from "react";

import { putStepSaid } from "@/lib/api";
import { highlightPieces } from "@/lib/replyCards";
import type { CardDetail } from "@/lib/cardDetails";
import { changedSentences, textParts } from "@/lib/textDraft";

/** What a change said on a text card did, for the card: the sentences it
 * wrote (marked), and Undo, which puts the words back as they read before
 * it (PUT /decisions/{id}/said). Call `before()` as words are said, then
 * load the card again; the change shows once its words arrive. */
export function useTextChanges(
  decisionId: number | null | undefined,
  message: string,
  said: Record<string, string>,
  reload: () => Promise<unknown>,
) {
  const [changed, setChanged] = useState<string[]>([]);
  const [undoTo, setUndoTo] = useState<Record<string, string> | null>(null);
  const prev = useRef<{ message: string; said: Record<string, string> } | null>(null);
  useEffect(() => {
    const was = prev.current;
    if (!was || was.message === message) return;
    prev.current = null;
    setChanged(changedSentences(was.message, message));
    setUndoTo(was.said);
  }, [message]);
  return {
    changed,
    before: () => {
      prev.current = { message, said };
    },
    undo:
      undoTo && decisionId != null
        ? async () => {
            await putStepSaid(decisionId, undoTo);
            prev.current = null;
            setUndoTo(null);
            setChanged([]);
            await reload();
          }
        : null,
  };
}

export default function TextDraft({
  details,
  changed = [],
  canEdit,
  disabled = false,
  onEdit,
}: {
  details: readonly CardDetail[];
  // Sentences the last change wrote.
  changed?: readonly string[];
  canEdit: boolean;
  disabled?: boolean;
  onEdit: () => void;
}) {
  const { quotes, to, message } = textParts(details);
  const pieces = changed.length > 0 ? highlightPieces(message, [...changed]) : [{ text: message, changed: false }];
  return (
    <div className="mt-3">
      {quotes.map((q) => (
        <div key={q.field} className="mb-2">
          <div className="mb-0.5 text-xs font-semibold uppercase tracking-wide text-fg-subtle">{q.field}</div>
          <p className="whitespace-pre-wrap break-words border-l-[3px] border-line pl-3 text-[15px] leading-snug text-fg-muted">
            {q.value}
          </p>
        </div>
      ))}
      <div className="mb-0.5 text-xs font-semibold uppercase tracking-wide text-fg-subtle">Your reply</div>
      <p className="text-sm text-fg-muted break-words">
        To <span className="font-semibold text-fg">{to || "this conversation"}</span> · from your phone
      </p>
      <div className="mt-2 flex justify-end">
        <p className="max-w-[88%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-accent-strong px-3.5 py-2.5 text-[15px] leading-snug text-white">
          {pieces.map((p, i) =>
            p.changed ? (
              <mark key={i} className="rounded bg-white/25 px-0.5 text-white">
                {p.text}
              </mark>
            ) : (
              <span key={i}>{p.text}</span>
            ),
          )}
        </p>
      </div>
      {canEdit && (
        <div className="mt-1 flex justify-end">
          <button
            type="button"
            disabled={disabled}
            onClick={onEdit}
            className="text-sm text-accent hover:underline disabled:opacity-50"
          >
            Edit the words myself
          </button>
        </div>
      )}
    </div>
  );
}
