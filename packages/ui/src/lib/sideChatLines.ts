// Side chat lines in the main chat. The plain names of the specialists that can lead a side chat, by registry
// key. Mirrors LEADS in packages/core/openexecutive/memory/side_chats.py
// (scripts/sideChatLines.test.mjs keeps the two the same), so a line in the
// main chat shows the right lead before the main chat's state has loaded.
export const LEAD_NAMES: Record<string, string> = {
  cfo: "Finance",
  gc: "Legal",
  chro: "People",
  coo: "Operations",
  cmo: "Marketing",
  cpo: "Product",
  sales: "Sales",
  cso: "Strategy",
  board_comms: "Board",
};

/** The plain name of a side chat's lead, or "" for the Executive. */
export function leadNameOf(lead: string | undefined): string {
  return lead && Object.hasOwn(LEAD_NAMES, lead) ? LEAD_NAMES[lead] : "";
}

/** What a side chat's line says after the "Lead: Title: " (or "Title: ")
 *  it starts with, when it does. */
export function lineAfterTitle(text: string, chat?: { lead_name: string; title: string }): string {
  if (!chat) return text;
  const heads = chat.lead_name ? [`${chat.lead_name}: ${chat.title}: `, `${chat.title}: `] : [`${chat.title}: `];
  for (const head of heads) {
    if (text.startsWith(head)) return text.slice(head.length);
  }
  return text;
}

/** For each side chat, the index of the newest line about it in the chat. */
export function newestLines(messages: readonly { note?: { side_chat: string } }[]): Map<string, number> {
  const newest = new Map<string, number>();
  messages.forEach((m, i) => {
    if (m.note?.side_chat) newest.set(m.note.side_chat, i);
  });
  return newest;
}

/** Whether a side chat's line shows as a card: only the newest line about
 *  a side chat the main chat still lists, once it is done or needs the
 *  person. Older lines were answered or moved on, so they stay a row. */
export function showsAsCard(status: string, known: boolean, newest: boolean): boolean {
  return status !== "working" && known && newest;
}
