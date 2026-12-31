"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Answer } from "@/components/answer";
import { Composer } from "@/components/composer";
import { ServerStatus, useServerStatus } from "@/components/server-status";
import { RefusedError, sendMessage } from "@/lib/api";
import { applyEvent, fail, newExchange, type Exchange } from "@/lib/chat";

const EXAMPLES = [
  { lang: "uz", text: "Jo'natmani qanday kuzatish mumkin?" },
  { lang: "ru", text: "Сколько дней идёт доставка?" },
  { lang: "en", text: "Can a courier pick up my parcel at home?" },
];

/** Closer to the end than this, the list follows the answer while it grows. */
const NEAR_END_PX = 80;

/** Everything lives only in this page: after a reload, a new conversation starts. */
export function Chat() {
  const server = useServerStatus();
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const conversationId = useRef<string | null>(null);
  const nextId = useRef(1);
  const running = useRef<AbortController | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const followEnd = useRef(true);

  const last = exchanges.at(-1);
  const answering = last?.state === "sending" || last?.state === "working";
  const canSend = server.status === "ready" && !answering;

  // Leaving the page ends the answer, so it does not cost more.
  useEffect(() => () => running.current?.abort(), []);

  // Do not pull the customer down while they read something further up.
  useLayoutEffect(() => {
    if (followEnd.current) scrollToEnd(list.current);
  }, [exchanges]);

  // The phone keyboard makes the list smaller. Then the last message must stay visible.
  useEffect(() => {
    const element = list.current;
    if (!element) return;
    const observer = new ResizeObserver(() => {
      if (followEnd.current) scrollToEnd(element);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  function rememberPosition() {
    const element = list.current;
    if (!element) return;
    const hidden = element.scrollHeight - element.scrollTop - element.clientHeight;
    followEnd.current = hidden < NEAR_END_PX;
  }

  async function ask(question: string) {
    const id = nextId.current++;
    const change = (update: (exchange: Exchange) => Exchange) =>
      setExchanges((all) => all.map((one) => (one.id === id ? update(one) : one)));

    followEnd.current = true;
    setExchanges((all) => [...all, newExchange(id, question)]);
    const stop = new AbortController();
    running.current = stop;

    try {
      for await (const event of sendMessage(question, conversationId.current, stop.signal)) {
        if (event.name === "conversation") conversationId.current = event.data.id;
        change((exchange) => applyEvent(exchange, event));
        if (event.name === "done" || event.name === "error") return;
      }
      // The stream ended, but the backend did not say that the answer is complete.
      change((exchange) => fail(exchange, { code: "no_connection" }));
    } catch (error) {
      const problem =
        error instanceof RefusedError ? error.problem : { code: "no_connection" };
      if (problem.code === "conversation_lost") conversationId.current = null;
      change((exchange) => fail(exchange, problem));
    }
  }

  function askAgain(failed: Exchange) {
    setExchanges((all) => all.filter((one) => one.id !== failed.id));
    void ask(failed.question);
  }

  return (
    <main className="flex h-dvh flex-col">
      <header className="border-b border-line px-4 py-2">
        <div className="mx-auto w-full max-w-2xl">
          <h1 className="font-semibold">EMU Express support assistant</h1>
          <p className="text-xs text-muted">
            Student project, not an official EMU Express service.
          </p>
          <ServerStatus {...server} />
        </div>
      </header>

      {/* relative: without it, the hidden sr-only labels make the whole page longer. */}
      <div
        ref={list}
        onScroll={rememberPosition}
        tabIndex={0}
        role="log"
        aria-label="Conversation"
        aria-busy={answering}
        className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5"
      >
        <div className="mx-auto flex w-full max-w-2xl flex-col gap-5">
          {exchanges.length === 0 && (
            <section className="flex flex-col items-start gap-3">
              <p>
                Ask about prices, delivery times, packaging or tracking, in Uzbek, Russian or
                English. Every answer shows where it comes from.
              </p>
              {EXAMPLES.map(({ lang, text }) => (
                <button
                  key={lang}
                  lang={lang}
                  type="button"
                  disabled={!canSend}
                  onClick={() => void ask(text)}
                  className="min-h-11 cursor-pointer rounded-2xl border border-line px-4 py-2 text-left hover:bg-soft disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {text}
                </button>
              ))}
            </section>
          )}
          {exchanges.map((exchange) => (
            <article key={exchange.id} className="flex flex-col gap-3">
              <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-accent px-4 py-2 whitespace-pre-wrap text-on-accent wrap-anywhere">
                <span className="sr-only">You: </span>
                {exchange.question}
              </p>
              <Answer
                exchange={exchange}
                onRetry={exchange === last && canSend ? () => askAgain(exchange) : undefined}
              />
            </article>
          ))}
        </div>
      </div>

      <Composer canSend={canSend} onSend={(message) => void ask(message)} />
    </main>
  );
}

function scrollToEnd(element: HTMLElement | null) {
  if (element) element.scrollTop = element.scrollHeight;
}
