"use client";

import { useCallback, useSyncExternalStore } from "react";

import { HOME_VIEW, tabForClick, tabFromHash, type DelegateTab } from "@/lib/reach";

// Which Delegate view is open: the page itself (no #hash) or one job's view.
// A link's #hash picks it (AS_YOU_HREF, AS_ME_HREF, APPROVALS_HREF, …),
// including a link clicked while the page is already open: the app's own
// links change the address without a hashchange, so a click on one is read
// here too. Opening a view from the page adds it to history, so Back returns
// to the page; a reload or a shared link opens the same view. Going back to
// the page from a view opened that way steps back in history too, so the
// page isn't in history twice.

let current: DelegateTab | null = null;
// The open view was opened from the page in this visit, one entry after it.
let openedFromHome = false;
const listeners = new Set<() => void>();

function set(tab: DelegateTab) {
  if (tab === current) return;
  if (tab !== HOME_VIEW) openedFromHome = current === HOME_VIEW;
  current = tab;
  listeners.forEach((fn) => fn());
}

function fromAddress() {
  const tab = tabFromHash(window.location.hash);
  set(tab);
  // Back, Forward or a typed hash: history no longer matches a click from the page.
  openedFromHome = false;
}

function onClick(event: MouseEvent) {
  const link = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
  if (!link) return;
  const tab = tabForClick({
    button: event.button,
    modified: event.metaKey || event.ctrlKey || event.shiftKey || event.altKey,
    target: link.target,
    href: link.href,
    origin: window.location.origin,
  });
  if (tab) set(tab);
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  if (listeners.size === 1) {
    current = tabFromHash(window.location.hash);
    window.addEventListener("hashchange", fromAddress);
    window.addEventListener("popstate", fromAddress);
    document.addEventListener("click", onClick, true);
  }
  fn();
  return () => {
    listeners.delete(fn);
    if (listeners.size === 0) {
      current = null;
      openedFromHome = false;
      window.removeEventListener("hashchange", fromAddress);
      window.removeEventListener("popstate", fromAddress);
      document.removeEventListener("click", onClick, true);
    }
  };
}

function snapshot(): DelegateTab {
  return current ?? tabFromHash(window.location.hash);
}

export function useDelegateTab(): [DelegateTab, (tab: DelegateTab) => void] {
  const tab = useSyncExternalStore<DelegateTab>(subscribe, snapshot, () => HOME_VIEW);
  const pick = useCallback((next: DelegateTab) => {
    const from = tabFromHash(window.location.hash);
    if (next === HOME_VIEW && from !== HOME_VIEW && openedFromHome) {
      // The page is the entry just before this one: go back to it.
      window.history.back();
      return;
    }
    const url = next === HOME_VIEW ? window.location.pathname + window.location.search : `#${next}`;
    if (from === HOME_VIEW && next !== HOME_VIEW) window.history.pushState(window.history.state, "", url);
    else window.history.replaceState(window.history.state, "", url);
    set(next);
  }, []);
  return [tab, pick];
}
