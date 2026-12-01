import { useCallback, useEffect, useRef } from "react";
import { fromEntry } from "@/lib/mainChatEntry";

// `fn`, made for the current chat entry: once a newer entry replaces the
// Chat it was given to, a call goes to `onStale` (or nowhere) instead (see
// fromEntry), since the replaced Chat may still finish a turn.
export function useEntryGuard<A extends unknown[]>(
  entry: number,
  fn: (...args: A) => void,
  onStale?: (...args: A) => void,
): (...args: A) => void {
  const current = useRef(entry);
  useEffect(() => {
    current.current = entry;
  }, [entry]);
  return useCallback(
    (...args: A) => fromEntry(entry, () => current.current, fn, onStale)(...args),
    [entry, fn, onStale],
  );
}
