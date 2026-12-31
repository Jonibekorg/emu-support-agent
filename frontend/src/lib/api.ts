import { stopAfter } from "./abort";
import type { ChatEvent, Problem } from "./chat";
import { readEvents } from "./sse";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010"
).replace(/\/+$/, "");

/** The backend needs at most about 3 minutes for an answer, and 1 more to wake up. */
const MAX_ANSWER_MS = 240_000;

/** True only when the backend is up and can reach its database. */
export async function isBackendReady(signal: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/health`, {
      cache: "no-store",
      signal: stopAfter(20_000, signal),
    });
    return response.ok;
  } catch {
    return false;
  }
}

/** The backend refused the message, so there is no answer to read. */
export class RefusedError extends Error {
  constructor(readonly problem: Problem) {
    super(problem.code);
  }
}

/**
 * Sends one message and gives the events of the answer.
 *
 * The browser calls the backend directly. Through our own website, all customers would have the
 * same address and share one message limit.
 */
export async function* sendMessage(
  message: string,
  conversationId: string | null,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal: stopAfter(MAX_ANSWER_MS, signal),
  });
  if (!response.ok || !response.body) {
    throw new RefusedError(await readProblem(response));
  }
  for await (const event of readEvents(response.body)) {
    yield event as ChatEvent;
  }
}

export async function readProblem(response: Response): Promise<Problem> {
  if (response.status === 404) return { code: "conversation_lost" };
  // Only our own refusals have a code. Others can be a text, a list or not JSON at all.
  const body = await response.json().catch(() => null);
  const code = body?.detail?.code;
  if (typeof code !== "string") return { code: "unavailable" };
  const { retry_after_s: retryAfterSeconds, message } = body.detail;
  return { code, retryAfterSeconds, message };
}
