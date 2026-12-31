/** Conversations, tickets and usage. See conversations.py, tickets.py and usage.py in backend/app/api. */

import { adminRequest } from "./admin";
import type { Source } from "./chat";

/** One part of a long list. next: what the backend needs for the following part, null at the end. */
export type Page<T> = { items: T[]; next: number | null };

export type ConversationSummary = {
  id: string;
  first_question: string;
  questions: number;
  last_message_at: string;
  answered: boolean;
  ticket_status: "open" | "closed" | null;
};

export type SavedMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  passages: (Source & { cited: boolean })[];
};

export type SavedConversation = {
  messages: SavedMessage[];
  tickets: { id: number; status: "open" | "closed"; contact: string | null }[];
};

export type Ticket = {
  id: number;
  summary: string;
  contact: string | null;
  status: "open" | "closed";
  created_at: string;
  conversation_id: string | null;
};

export type Usage = {
  today: {
    cost_usd: number;
    max_cost_usd: number;
    ai_calls: number;
    max_ai_calls: number;
    has_room: boolean;
    resets_in_s: number;
  };
  days: {
    day: string;
    questions: number;
    ai_calls: number;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
    average_call_ms: number | null;
  }[];
};

export async function listConversations(before?: number): Promise<Page<ConversationSummary>> {
  const path = before ? `/conversations?before=${before}` : "/conversations";
  const { conversations, next } = await (await adminRequest(path)).json();
  return { items: conversations, next };
}

export async function readConversation(id: string): Promise<SavedConversation> {
  return (await adminRequest(`/conversations/${encodeURIComponent(id)}`)).json();
}

export async function listTickets(
  status: Ticket["status"],
  before?: number,
): Promise<Page<Ticket>> {
  const more = before ? `&before=${before}` : "";
  const { tickets, next } = await (await adminRequest(`/tickets?status=${status}${more}`)).json();
  return { items: tickets, next };
}

export async function closeTicket(id: number): Promise<void> {
  await adminRequest(`/tickets/${id}/close`, { method: "POST" });
}

export async function readUsage(): Promise<Usage> {
  return (await adminRequest("/usage")).json();
}
