export type ServerSentEvent = { name: string; data: unknown };

/**
 * Reads server-sent events from a POST answer. (The browser's own EventSource can only send GET.)
 *
 * The network cuts the stream at any byte, also in the middle of a Cyrillic letter. So we keep the
 * unfinished end until the empty line that closes an event has arrived.
 */
export async function* readEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ServerSentEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const event = parseEvent(block);
        if (event) yield event;
      }
    }
  } finally {
    // Also runs when nobody reads on, so that the connection never stays open.
    await reader.cancel().catch(() => {});
  }
}

function parseEvent(block: string): ServerSentEvent | null {
  let name = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) name = line.slice(7);
    if (line.startsWith("data: ")) data = line.slice(6);
  }
  return name && data ? { name, data: JSON.parse(data) } : null;
}
