/** One question with its answer, and how every event from the backend changes it. No React here. */

export type Source = {
  number: number;
  document_name: string;
  source_url: string | null;
  content: string;
};

/** The events are described at the top of backend/app/api/chat.py. */
export type ChatEvent =
  | { name: "conversation"; data: { id: string } }
  | { name: "sources"; data: { sources: Source[] } }
  | { name: "ticket"; data: { id: number; has_contact: boolean } }
  | { name: "text"; data: { text: string } }
  | { name: "citations"; data: { numbers: number[] } }
  | { name: "done"; data: object }
  | { name: "error"; data: { code: string } };

/** message: only for admins, written by the backend. */
export type Problem = { code: string; retryAfterSeconds?: number; message?: string };

export type Exchange = {
  id: number;
  question: string;
  /** sending: the backend has not reacted yet. working: it is searching or writing. */
  state: "sending" | "working" | "done" | "failed";
  text: string;
  sources: Source[];
  cited: number[];
  ticket: { id: number; has_contact: boolean } | null;
  problem: Problem | null;
};

export function newExchange(id: number, question: string): Exchange {
  return {
    id,
    question,
    state: "sending",
    text: "",
    sources: [],
    cited: [],
    ticket: null,
    problem: null,
  };
}

export function applyEvent(exchange: Exchange, event: ChatEvent): Exchange {
  switch (event.name) {
    case "conversation":
      return { ...exchange, state: "working" };
    case "sources": // Comes again after a second search, with new numbers.
      return { ...exchange, sources: [...exchange.sources, ...event.data.sources] };
    case "ticket":
      return { ...exchange, ticket: event.data };
    case "text":
      return { ...exchange, text: exchange.text + event.data.text };
    case "citations":
      return { ...exchange, cited: event.data.numbers };
    case "done":
      return { ...exchange, state: "done" };
    case "error":
      return fail(exchange, { code: event.data.code });
    default: // A newer backend may send events that this page does not know yet.
      return exchange;
  }
}

export function fail(exchange: Exchange, problem: Problem): Exchange {
  return { ...exchange, state: "failed", problem };
}

/** "Yes [2][3]." becomes ["Yes ", 2, 3, "."]. */
export function splitCitations(text: string): (string | number)[] {
  return text
    .split(/(\[\d+\])/)
    .filter((part) => part !== "")
    .map((part) => (/^\[\d+\]$/.test(part) ? Number(part.slice(1, -1)) : part));
}

/** Why the backend refused a request. */
export async function readProblem(response: Response): Promise<Problem> {
  // Only our own refusals have a code. Others can be a text, a list or not JSON at all.
  const body = await response.json().catch(() => null);
  const code = body?.detail?.code;
  if (typeof code !== "string") {
    return { code: response.status === 404 ? "conversation_lost" : "unavailable" };
  }
  const { retry_after_s: retryAfterSeconds, message } = body.detail;
  return { code, retryAfterSeconds, message };
}

export function problemText({ code, retryAfterSeconds, message }: Problem): string {
  switch (code) {
    case "bad_document":
      return message ?? "This document cannot be used.";
    case "document_not_found":
      return "This document is already deleted.";
    case "conversation_not_found":
      return "This conversation does not exist.";
    case "ticket_not_found":
      return "This ticket does not exist any more.";
    case "too_many_messages":
      return `You have sent a lot of messages. Please try again ${waitText(retryAfterSeconds)}.`;
    case "daily_limit":
      return `The assistant has reached its limit for today. Please try again ${waitText(retryAfterSeconds)}.`;
    case "busy":
      return "The assistant is busy. Please try again in a minute.";
    case "wrong_login":
      return "The email or the password is wrong.";
    case "too_many_attempts":
      return `Too many wrong passwords. Please try again ${waitText(retryAfterSeconds)}.`;
    case "conversation_lost":
      return "This conversation is no longer available. Try again to start a new one.";
    case "no_connection":
      return "The connection was lost. Check your internet and try again.";
    default:
      return "This does not work right now. Please try again later.";
  }
}

/** After a daily limit, trying again at once cannot help. */
export function canRetry({ retryAfterSeconds = 0 }: Problem): boolean {
  return retryAfterSeconds <= 5 * 60;
}

export function waitText(seconds: number | undefined): string {
  if (!seconds) return "later";
  if (seconds <= 90) return `in ${seconds} seconds`;
  const minutes = Math.ceil(seconds / 60);
  if (minutes <= 90) return `in about ${minutes} minutes`;
  return `in about ${Math.ceil(minutes / 60)} hours`;
}
