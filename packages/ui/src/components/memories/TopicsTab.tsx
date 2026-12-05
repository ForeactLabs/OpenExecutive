"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import Button from "@/components/ui/Button";
import { PageSpinner } from "@/components/ui/Spinner";
import {
  editTopicPage,
  forgetTopicPage,
  listTopicPages,
  removeTopicLine,
  type TopicKind,
  type TopicLine,
  type TopicPage,
} from "@/lib/api";

import { EmptyState } from "./shared";

// Memory → Topics: one page per thing the signed-in person works on with the
// Executive (memory.topics): where it stands, what it knows and what it did.
// The look-back keeps them up to date after each chat; the person renames a
// page, rewrites where it stands, removes a line, or forgets the page.
// Theirs alone. `?page=<id>` opens one page.

const NOTHING_YET =
  "Nothing here yet. After we talk about something, I keep a page for it: what I know, where it stands, and what I've done.";

export const KIND_MARK: Record<TopicKind, string> = {
  you: "🙂",
  person: "👤",
  company: "🏢",
  project: "🚀",
  errand: "🧭",
};

/** "Dec 5", or with the year when it isn't this one. */
export function topicDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(sameYear ? {} : { year: "numeric" }) });
}

/** The line under a page's title in a list: where it stands, else its newest known line. */
export function topicSummary(page: TopicPage): string {
  return page.stands || page.known[0]?.text || page.done[0]?.text || "";
}

export default function TopicsTab() {
  const wanted = Number(useSearchParams().get("page") ?? "");
  // undefined while loading; null when this viewer keeps none.
  const [pages, setPages] = useState<TopicPage[] | null | undefined>(undefined);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    listTopicPages()
      .then((rows) => {
        if (!cancelled) setPages(rows);
      })
      .catch(() => {
        if (cancelled) return;
        setFailed(true);
        setPages([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (pages === undefined) return <PageSpinner />;
  if (failed) return <EmptyState message="Couldn't load your topics. Try again in a moment." />;
  if (pages === null) {
    return <EmptyState message="This is kept for people on the People list, once they're signed in." />;
  }
  const open = pages.find((p) => p.id === wanted);
  if (open) {
    return (
      <TopicPageView
        page={open}
        onChanged={(next) => setPages((rows) => (rows ?? []).map((r) => (r.id === next.id ? next : r)))}
        onForgotten={() => setPages((rows) => (rows ?? []).filter((r) => r.id !== open.id))}
      />
    );
  }
  if (pages.length === 0) return <EmptyState message={NOTHING_YET} />;
  return (
    <ul className="divide-y divide-line">
      {pages.map((p) => (
        <li key={p.id}>
          <TopicRow page={p} />
        </li>
      ))}
    </ul>
  );
}

export function TopicRow({ page }: { page: TopicPage }) {
  return (
    <Link
      href={`/memories?tab=topics&page=${page.id}`}
      className="flex items-center gap-3 py-3 min-w-0 group"
    >
      <span className="shrink-0 grid h-10 w-10 place-items-center rounded-xl bg-surface-overlay text-lg" aria-hidden>
        {KIND_MARK[page.kind] ?? "🧭"}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-semibold text-fg break-words group-hover:underline">{page.title}</span>
        <span className="block text-sm text-fg-muted break-words line-clamp-1">{topicSummary(page)}</span>
      </span>
      {page.new_lines > 0 && (
        <span className="shrink-0 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-semibold text-emerald-600">
          {page.new_lines} new
        </span>
      )}
      <span className="shrink-0 hidden sm:inline text-sm text-fg-muted">Updated {topicDate(page.updated_at)}</span>
    </Link>
  );
}

function SectionTitle({ children }: { children: string }) {
  return <h3 className="mt-6 text-xs font-semibold uppercase tracking-wide text-fg-muted">{children}</h3>;
}

function TopicPageView({
  page,
  onChanged,
  onForgotten,
}: {
  page: TopicPage;
  onChanged: (p: TopicPage) => void;
  onForgotten: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(page.title);
  const [stands, setStands] = useState(page.stands);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (what: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setError(null);
    try {
      await what();
    } catch (err) {
      setError(err instanceof Error ? err.message : fallback);
    } finally {
      setBusy(false);
    }
  };

  const removeLine = (line: TopicLine) =>
    run(async () => onChanged(await removeTopicLine(page.id, line.id)), "Couldn't remove it.");

  return (
    <div className="py-4">
      <Link href="/memories?tab=topics" className="text-sm font-semibold text-accent hover:underline">
        ‹ All topics
      </Link>
      <div className="mt-3 flex items-center gap-3">
        <span className="grid h-12 w-12 place-items-center rounded-xl bg-surface-overlay text-2xl" aria-hidden>
          {KIND_MARK[page.kind] ?? "🧭"}
        </span>
        {editing ? (
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            aria-label="Page name"
            className="min-w-0 flex-1 bg-surface border border-line rounded-xl px-3 py-2.5 text-lg font-semibold text-fg focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
        ) : (
          <h2 className="min-w-0 text-2xl font-bold text-fg break-words">{page.title}</h2>
        )}
      </div>
      <p className="mt-1 text-sm text-fg-muted">
        Updated {topicDate(page.updated_at)} · only you see this
        {page.title_outside ? " · name from something I read" : ""}
      </p>

      <SectionTitle>Where it stands</SectionTitle>
      {editing ? (
        <textarea
          value={stands}
          onChange={(e) => setStands(e.target.value)}
          rows={3}
          aria-label="Where it stands"
          className="mt-2 w-full bg-surface border border-line rounded-xl px-3 py-2.5 text-[15px] text-fg focus:outline-none focus:ring-2 focus:ring-accent/40"
        />
      ) : (
        <p className="mt-2 rounded-xl bg-surface-overlay px-4 py-3 text-[15px] text-fg leading-relaxed">
          {page.stands || "Nothing yet."}
          {page.stands && page.stands_outside ? (
            <span className="block mt-1 text-sm text-fg-muted">From something I read</span>
          ) : null}
        </p>
      )}

      <SectionTitle>What I know</SectionTitle>
      {page.known.length === 0 ? (
        <p className="mt-2 text-[15px] text-fg-muted">Nothing yet.</p>
      ) : (
        <ul className="mt-1 divide-y divide-line">
          {page.known.map((line) => (
            <li key={line.id} className="flex items-start gap-3 py-3 min-w-0">
              <div className="min-w-0 flex-1">
                <div className={`text-[15px] text-fg break-words ${line.new ? "font-semibold" : ""}`}>{line.text}</div>
                <div className="text-sm text-fg-muted mt-0.5">
                  {line.by === "person" ? "You changed it" : line.source || "Kept"}, {topicDate(line.at)}
                  {line.from_outside ? " · from something I read" : ""}
                </div>
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={() => void removeLine(line)}
                aria-label={`Remove ${line.text}`}
                className="shrink-0 min-h-touch px-2 text-sm text-fg-muted rounded-lg hover:bg-surface-overlay"
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      <SectionTitle>What I&apos;ve done</SectionTitle>
      {page.done.length === 0 ? (
        <p className="mt-2 text-[15px] text-fg-muted">Nothing yet.</p>
      ) : (
        <ul className="mt-1 divide-y divide-line">
          {page.done.map((line) => (
            <li key={line.id} className="flex items-start gap-4 py-3 min-w-0">
              <span className="shrink-0 w-14 pt-0.5 text-sm text-fg-muted">{topicDate(line.at)}</span>
              <span className="min-w-0 flex-1 text-[15px] text-fg break-words">{line.text}</span>
              <button
                type="button"
                disabled={busy}
                onClick={() => void removeLine(line)}
                aria-label={`Remove ${line.text}`}
                className="shrink-0 min-h-touch px-2 text-sm text-fg-muted rounded-lg hover:bg-surface-overlay"
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      {error && <p className="mt-4 text-sm text-red-500">{error}</p>}
      <div className="mt-6 flex flex-wrap items-center gap-2">
        {editing ? (
          <>
            <Button
              variant="primary"
              size="sm"
              className="!h-10"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  onChanged(await editTopicPage(page.id, { title, stands }));
                  setEditing(false);
                }, "Couldn't save that change.")
              }
            >
              Save
            </Button>
            <Button variant="ghost" size="sm" className="!h-10" disabled={busy} onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </>
        ) : confirming ? (
          <>
            <Button
              variant="ghost"
              size="sm"
              className="!h-10 !text-red-500"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await forgetTopicPage(page.id);
                  // Back to the list, which no longer has it.
                  onForgotten();
                }, "Couldn't remove it.")
              }
            >
              Forget it
            </Button>
            <Button variant="ghost" size="sm" className="!h-10" disabled={busy} onClick={() => setConfirming(false)}>
              Keep
            </Button>
          </>
        ) : (
          <>
            <Button
              variant="ghost"
              size="sm"
              className="!h-10"
              onClick={() => {
                setTitle(page.title);
                setStands(page.stands);
                setEditing(true);
              }}
            >
              Edit
            </Button>
            <Button variant="ghost" size="sm" className="!h-10 !text-fg-muted" onClick={() => setConfirming(true)}>
              Forget this page
            </Button>
          </>
        )}
      </div>
    </div>
  );
}
