// Where a fresh ask goes: the person's main chat with the Executive, with its
// messages so far. If the main chat can't be read, a new chat (no id, no
// messages), as before there was a main chat.
export async function mainChatEntry<M>(
  getMain: () => Promise<{ session_id: string }>,
  getMessages: (sessionId: string) => Promise<M[]>,
): Promise<{ sessionId: string | undefined; messages: M[] }> {
  try {
    const main = await getMain();
    return { sessionId: main.session_id, messages: await getMessages(main.session_id) };
  } catch {
    return { sessionId: undefined, messages: [] };
  }
}
