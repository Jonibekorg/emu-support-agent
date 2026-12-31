"use client";

import { useEffect, useRef, useState } from "react";
import {
  canRetry,
  problemText,
  splitCitations,
  type Exchange,
  type Source,
} from "@/lib/chat";

const SHOW_WAKING_AFTER_MS = 6_000;

export function Answer({ exchange, onRetry }: { exchange: Exchange; onRetry?: () => void }) {
  const [openSource, setOpenSource] = useState<number | null>(null);
  const { state, text, ticket, problem } = exchange;
  const cited = exchange.cited.flatMap(
    (number) => exchange.sources.find((source) => source.number === number) ?? [],
  );
  const toggle = (number: number) => setOpenSource(openSource === number ? null : number);

  return (
    <div className="flex flex-col items-start gap-3">
      <span className="sr-only">Assistant:</span>
      {text.trim() && (
        <p className="leading-7 whitespace-pre-wrap wrap-anywhere">
          {splitCitations(text.trim()).map((part, index) =>
            typeof part === "string" ? (
              part
            ) : (
              <CitationMark
                key={index}
                number={part}
                open={openSource === part}
                // The list of sources comes at the end of the answer.
                onClick={exchange.cited.includes(part) ? () => toggle(part) : undefined}
              />
            ),
          )}
        </p>
      )}
      {(state === "sending" || state === "working") && <Waiting exchange={exchange} />}
      {ticket && <TicketCard {...ticket} />}
      {cited.length > 0 && (
        <section aria-label="Sources" className="w-full">
          <h2 className="text-sm font-medium text-muted">Sources</h2>
          <ul>
            {cited.map((source) => (
              <SourceItem
                key={source.number}
                source={source}
                open={openSource === source.number}
                onToggle={() => toggle(source.number)}
              />
            ))}
          </ul>
        </section>
      )}
      {problem && (
        <div role="alert" className="rounded-2xl border border-danger px-4 py-3">
          {text.trim() && <p>This answer is not complete.</p>}
          <p>{problemText(problem)}</p>
          {onRetry && canRetry(problem) && (
            <button
              type="button"
              onClick={onRetry}
              className="min-h-11 cursor-pointer font-medium underline"
            >
              Try again
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function CitationMark({
  number,
  open,
  onClick,
}: {
  number: number;
  open: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      disabled={!onClick}
      onClick={onClick}
      aria-expanded={open}
      aria-label={`Source ${number}`}
      // The invisible border from "before" makes it easier to hit with a finger.
      className="relative mx-0.5 inline-block min-w-6 cursor-pointer rounded-md bg-soft px-1.5 text-sm leading-6 font-medium text-link before:absolute before:-inset-x-1 before:-inset-y-2 disabled:cursor-default"
    >
      {number}
    </button>
  );
}

export function SourceItem({
  source,
  open,
  onToggle,
}: {
  source: Source;
  open: boolean;
  onToggle: () => void;
}) {
  const item = useRef<HTMLLIElement>(null);
  const link = /^https?:\/\//.test(source.source_url ?? "") ? source.source_url : null;

  // It can be opened from the text above, while the list itself is not on the screen.
  useEffect(() => {
    if (open) item.current?.scrollIntoView({ block: "nearest" });
  }, [open]);

  return (
    <li ref={item} className="border-b border-line last:border-b-0">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex min-h-11 w-full cursor-pointer items-center gap-2 py-2 text-left text-sm"
      >
        <span className="min-w-6 shrink-0 rounded-md bg-soft px-1.5 text-center leading-6 font-medium text-link">
          {source.number}
        </span>
        <span className="min-w-0 flex-1 wrap-anywhere">{source.document_name}</span>
        <span className="shrink-0 text-link">{open ? "Hide" : "Show text"}</span>
      </button>
      {open && (
        <div className="pb-3 text-sm">
          <blockquote className="rounded-lg bg-soft px-3 py-2 leading-6 whitespace-pre-wrap wrap-anywhere">
            {source.content}
          </blockquote>
          {link && (
            <a
              href={link}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-11 items-center text-link underline"
            >
              Open the document
            </a>
          )}
        </div>
      )}
    </li>
  );
}

function TicketCard({ id, has_contact }: { id: number; has_contact: boolean }) {
  return (
    <div className="rounded-2xl border border-line bg-soft px-4 py-3">
      <p className="font-medium">Ticket {id} is open</p>
      <p className="text-sm">
        {has_contact
          ? "A human will contact you."
          : "Write your phone number or Telegram name here in the chat, so that a human can contact you."}
      </p>
    </div>
  );
}

function Waiting({ exchange }: { exchange: Exchange }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SHOW_WAKING_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  let text = "Searching the documents…";
  if (exchange.text.trim()) text = "Writing…";
  else if (exchange.sources.length > 0) text = "Reading the documents…";
  // The backend reacts at once if it is awake. It can fall asleep while the page stays open.
  else if (exchange.state === "sending" && slow) text = "The server is waking up…";

  return <p className="animate-pulse text-sm text-muted motion-reduce:animate-none">{text}</p>;
}
