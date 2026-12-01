// The plain names of the specialists that can lead a side chat, by registry
// key. Mirrors LEADS in packages/core/openexecutive/memory/side_chats.py
// (scripts/sideChatLeads.test.mjs keeps the two the same), so a line in the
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
