// A yes pressed on a chat card while the reply that held it is still being
// written. The OK goes through the chat as a turn of its own, so it can only
// go once that reply ends: until then it is kept here, by card id, and the
// card says it will go then. The card is shown again under the finished
// reply (a new copy of it), which takes the OK from here and sends it.
//
// In memory only: leaving the chat drops it, and the card asks again.

export interface OkAfterReply {
  input?: Record<string, string>;
}

const kept = new Map<number, OkAfterReply>();

export function keepOk(id: number, ok: OkAfterReply = {}): void {
  kept.set(id, ok);
}

export function hasOk(id: number): boolean {
  return kept.has(id);
}

// Hands the OK over once, so two copies of the card never both send it.
export function takeOk(id: number): OkAfterReply | null {
  const ok = kept.get(id);
  if (ok === undefined) return null;
  kept.delete(id);
  return ok;
}

export function dropOk(id: number): void {
  kept.delete(id);
}
