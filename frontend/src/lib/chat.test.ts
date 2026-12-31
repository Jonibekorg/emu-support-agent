import assert from "node:assert/strict";
import { test } from "node:test";
import { stopAfter } from "./abort.ts";
import {
  applyEvent,
  canRetry,
  newExchange,
  problemText,
  readProblem,
  splitCitations,
  type ChatEvent,
  type Source,
} from "./chat.ts";
import { readEvents, type ServerSentEvent } from "./sse.ts";

const STREAM =
  'event: conversation\ndata: {"id": "abc"}\n\n' +
  'event: text\ndata: {"text": "Доставка стоит 25 000 so\'m [1].\\n\\nРахмат 📦"}\n\n' +
  "event: done\ndata: {}\n\n";

function streamOf(...pieces: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      pieces.forEach((piece) => controller.enqueue(piece));
      controller.close();
    },
  });
}

async function readAll(stream: ReadableStream<Uint8Array>): Promise<ServerSentEvent[]> {
  const events = [];
  for await (const event of readEvents(stream)) events.push(event);
  return events;
}

function source(number: number): Source {
  return { number, document_name: "FAQ", source_url: null, content: `Text ${number}` };
}

test("the network can cut the stream at every byte", async () => {
  const bytes = new TextEncoder().encode(STREAM);
  const expected = [
    { name: "conversation", data: { id: "abc" } },
    { name: "text", data: { text: "Доставка стоит 25 000 so'm [1].\n\nРахмат 📦" } },
    { name: "done", data: {} },
  ];
  for (let cut = 0; cut <= bytes.length; cut++) {
    assert.deepEqual(await readAll(streamOf(bytes.slice(0, cut), bytes.slice(cut))), expected);
  }
  const single = [...bytes].map((byte) => Uint8Array.of(byte));
  assert.deepEqual(await readAll(streamOf(...single)), expected);
});

test("an event that was cut off is not used", async () => {
  const bytes = new TextEncoder().encode('event: text\ndata: {"text": "a"}\n\nevent: text\ndata: {"te');
  assert.deepEqual(await readAll(streamOf(bytes)), [{ name: "text", data: { text: "a" } }]);
});

test("the events build the answer", () => {
  const events: ChatEvent[] = [
    { name: "conversation", data: { id: "abc" } },
    { name: "sources", data: { sources: [source(1), source(2)] } },
    { name: "sources", data: { sources: [source(3)] } },
    { name: "ticket", data: { id: 7, has_contact: false } },
    { name: "text", data: { text: "Yes " } },
    { name: "text", data: { text: "[3]." } },
    { name: "citations", data: { numbers: [3] } },
    { name: "done", data: {} },
  ];
  const answer = events.reduce(applyEvent, newExchange(1, "Question?"));
  assert.equal(answer.state, "done");
  assert.equal(answer.text, "Yes [3].");
  assert.deepEqual(answer.sources.map((s) => s.number), [1, 2, 3]);
  assert.deepEqual(answer.cited, [3]);
  assert.deepEqual(answer.ticket, { id: 7, has_contact: false });
});

test("an error keeps the text that has already arrived", () => {
  const events: ChatEvent[] = [
    { name: "text", data: { text: "Half an ans" } },
    { name: "error", data: { code: "busy" } },
  ];
  const answer = events.reduce(applyEvent, newExchange(1, "Question?"));
  assert.equal(answer.state, "failed");
  assert.equal(answer.text, "Half an ans");
  assert.deepEqual(answer.problem, { code: "busy" });
});

test("citations are separated from the text", () => {
  assert.deepEqual(splitCitations("Yes [2][13]. [a] <b>"), ["Yes ", 2, 13, ". [a] <b>"]);
  assert.deepEqual(splitCitations(""), []);
});

test("the waiting time is easy to read", () => {
  const text = (seconds: number) =>
    problemText({ code: "too_many_messages", retryAfterSeconds: seconds });
  assert.match(text(42), /in 42 seconds/);
  assert.match(text(600), /in about 10 minutes/);
  assert.match(text(40_000), /in about 12 hours/);
});

test("trying again is offered only when it can help soon", () => {
  assert.equal(canRetry({ code: "busy" }), true);
  assert.equal(canRetry({ code: "too_many_messages", retryAfterSeconds: 42 }), true);
  assert.equal(canRetry({ code: "daily_limit", retryAfterSeconds: 40_000 }), false);
});

test("a request stops when the page closes or the time is over", async () => {
  const page = new AbortController();
  const signal = stopAfter(1_000, page.signal);
  assert.equal(signal.aborted, false);
  page.abort();
  assert.equal(signal.aborted, true);
  assert.equal(stopAfter(1_000, page.signal).aborted, true);

  const late = stopAfter(5, new AbortController().signal);
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.equal(late.aborted, true);
});

test("a refusal keeps its own code, also with the status 404", async () => {
  const refuse = (status: number, body: string) => readProblem(new Response(body, { status }));
  const deleted = await refuse(404, '{"detail": {"code": "document_not_found"}}');
  assert.equal(problemText(deleted), "This document is already deleted.");
  const busy = await refuse(503, '{"detail": {"code": "busy", "retry_after_s": 60}}');
  assert.equal(busy.retryAfterSeconds, 60);
  // The chat answers with a text if the conversation is gone.
  assert.equal((await refuse(404, '{"detail": "Not found"}')).code, "conversation_lost");
  assert.equal((await refuse(502, "<html>")).code, "unavailable");
});
