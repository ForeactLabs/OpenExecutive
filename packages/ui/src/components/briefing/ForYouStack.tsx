"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import Icon from "@/components/Icon";
import { STACK_WORDS, stackCount, type StackKind } from "@/lib/forYouStacks";

import { buttonClass } from "../ui/Button";

// One stack in Home's For you (lib/forYouStacks.ts): the texts, or the
// emails, waiting on you, one line each with Skip and Do it on the row. A
// row opens to its full card in place. Skip and Do it are what the card's
// own buttons do; a Do it that needs more than one tap (a second yes, a
// changed wording) opens the card instead.

/** What a stack's row shows and does. */
export interface StackRow {
  title: string;
  line: string;
  /** The card's own Do it, from the row. "open" when it needs the card
   *  (a second yes): the row opens to it. Absent: the row only opens. */
  onDo?: () => Promise<"done" | "open">;
  doLabel?: string;
}

export interface StackItem {
  key: string;
  row: StackRow;
  /** What the card's own Skip does. */
  clear: () => Promise<void>;
  render: (emphasized: boolean) => ReactNode;
}

export function ForYouStack({
  kind,
  items,
  onChanged,
}: {
  kind: StackKind;
  items: StackItem[];
  /** Something on a row was done or skipped: Home reloads. */
  onChanged: () => void;
}) {
  const words = STACK_WORDS[kind];
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState<Record<string, string>>({});
  const [gone, setGone] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [skippingAll, setSkippingAll] = useState(false);
  const shown = items.filter((i) => !gone.has(i.key));
  if (shown.length === 0) return null;

  const run = async (item: StackItem, label: string, act: () => Promise<"done" | "open" | void>) => {
    setBusy((b) => ({ ...b, [item.key]: label }));
    setError(null);
    try {
      const out = await act();
      if (out === "open") setOpen(item.key);
      else {
        setGone((g) => new Set(g).add(item.key));
        onChanged();
      }
    } catch (e) {
      setError(e instanceof Error && e.message ? e.message : "That didn't work. Try again.");
      setOpen(item.key);
    } finally {
      setBusy((b) => {
        const next = { ...b };
        delete next[item.key];
        return next;
      });
    }
  };
  const skipAll = async () => {
    if (skippingAll) return;
    setSkippingAll(true);
    setError(null);
    const results = await Promise.allSettled(shown.map((i) => i.clear()));
    const left = shown.filter((_, n) => results[n].status === "rejected");
    setGone(new Set(items.map((i) => i.key).filter((k) => !left.some((l) => l.key === k))));
    if (left.length > 0) setError(`Couldn't skip ${left.length}. Try again.`);
    setSkippingAll(false);
    onChanged();
  };

  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-surface-elevated">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-surface px-4 py-2.5">
        <Icon name={kind === "text" ? "text" : "mail"} size="w-4 h-4" className="flex-shrink-0 text-fg-muted" />
        <h3 className="text-[15px] font-semibold text-fg">
          {words.title} <span className="font-normal text-fg-muted">{stackCount(shown.length)}</span>
        </h3>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <button
            type="button"
            disabled={skippingAll}
            onClick={() => void skipAll()}
            className="font-medium text-fg-muted hover:text-fg disabled:opacity-50"
          >
            {skippingAll ? "Skipping…" : "Skip all"}
          </button>
          <Link href={words.href} className="font-medium text-accent hover:underline">
            {words.open}
          </Link>
        </div>
      </div>
      <ul className="divide-y divide-line">
        {shown.map((item) => {
          const isOpen = open === item.key;
          const doing = busy[item.key];
          return (
            <li key={item.key}>
              <div className="flex items-center gap-3 px-4 py-3">
                <button
                  type="button"
                  onClick={() => setOpen(isOpen ? null : item.key)}
                  aria-expanded={isOpen}
                  className="group min-w-0 flex-1 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
                >
                  <div className="truncate text-[15px] font-medium text-fg group-hover:text-accent">{item.row.title}</div>
                  {item.row.line && <div className="truncate text-sm text-fg-muted">{item.row.line}</div>}
                </button>
                {!isOpen && (
                  <div className="flex flex-shrink-0 items-center gap-3">
                    <button
                      type="button"
                      disabled={Boolean(doing) || skippingAll}
                      onClick={() => void run(item, "Skipping…", item.clear)}
                      className={buttonClass("secondary", "sm")}
                    >
                      {doing === "Skipping…" ? doing : "Skip"}
                    </button>
                    {item.row.onDo ? (
                      <button
                        type="button"
                        disabled={Boolean(doing) || skippingAll}
                        onClick={() => void run(item, "Working…", item.row.onDo!)}
                        className={buttonClass("primary", "sm")}
                      >
                        {doing === "Working…" ? doing : item.row.doLabel ?? "Do it"}
                      </button>
                    ) : (
                      <span aria-hidden className="text-lg text-fg-muted">
                        ›
                      </span>
                    )}
                  </div>
                )}
              </div>
              {isOpen && <div className="border-t border-line p-3">{item.render(false)}</div>}
            </li>
          );
        })}
      </ul>
      {error && (
        <p className="px-4 pb-3 text-sm text-red-500" role="status">
          {error}
        </p>
      )}
    </div>
  );
}
