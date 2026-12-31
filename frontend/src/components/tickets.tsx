"use client";

import { useCallback, useState } from "react";
import { dateAndTime, LoadState, ShowMore, useAdminData } from "@/components/admin-data";
import { errorText, isLoggedOut } from "@/lib/admin";
import { closeTicket, listTickets, type Ticket } from "@/lib/admin-pages";

const STATUSES = [
  { status: "open", label: "Open" },
  { status: "closed", label: "Closed" },
] as const;

export function Tickets({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [status, setStatus] = useState<Ticket["status"]>("open");
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">Tickets</h2>
      <fieldset className="flex gap-x-5">
        <legend className="sr-only">Which tickets</legend>
        {STATUSES.map((one) => (
          <label key={one.status} className="flex min-h-11 cursor-pointer items-center gap-2">
            <input
              type="radio"
              name="status"
              checked={status === one.status}
              onChange={() => setStatus(one.status)}
              className="size-4 accent-accent"
            />
            {one.label}
          </label>
        ))}
      </fieldset>
      {/* key: a new list for the other status, so a late answer cannot mix them. */}
      <TicketList key={status} status={status} onLoggedOut={onLoggedOut} />
    </section>
  );
}

function TicketList({
  status,
  onLoggedOut,
}: {
  status: Ticket["status"];
  onLoggedOut: () => void;
}) {
  const load = useCallback(() => listTickets(status), [status]);
  const { data, setData, error, reload } = useAdminData(load, onLoggedOut);
  return (
    <>
      <LoadState loading={!data} error={error} onRetry={() => void reload()} />
      {data?.items.length === 0 && data.next === null && (
        <p className="text-muted">There are no {status} tickets.</p>
      )}
      <ul>
        {data?.items.map((one) => (
          <TicketItem
            key={one.id}
            ticket={one}
            onLoggedOut={onLoggedOut}
            onClosed={() =>
              setData(
                (now) => now && { ...now, items: now.items.filter((other) => other.id !== one.id) },
              )
            }
          />
        ))}
      </ul>
      {data && (
        <ShowMore
          page={data}
          load={(before) => listTickets(status, before)}
          onLoaded={(more) =>
            setData((now) => ({ ...more, items: [...(now?.items ?? []), ...more.items] }))
          }
          onLoggedOut={onLoggedOut}
        />
      )}
    </>
  );
}

function TicketItem({
  ticket,
  onClosed,
  onLoggedOut,
}: {
  ticket: Ticket;
  onClosed: () => void;
  onLoggedOut: () => void;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "closing">("idle");
  const [error, setError] = useState("");

  async function close() {
    setStep("closing");
    setError("");
    try {
      await closeTicket(ticket.id);
      onClosed();
    } catch (problem) {
      if (isLoggedOut(problem)) return onLoggedOut();
      setError(errorText(problem));
      setStep("idle");
    }
  }

  const button = "min-h-11 cursor-pointer font-medium underline disabled:opacity-50";
  return (
    <li className="flex flex-col gap-1 border-t border-line py-3">
      <p className="text-sm text-muted">
        Ticket {ticket.id} · {dateAndTime(ticket.created_at)}
      </p>
      <p className="whitespace-pre-wrap wrap-anywhere">{ticket.summary}</p>
      <p className="text-sm wrap-anywhere">
        Contact: {ticket.contact ?? "none, the customer left nothing"}
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="flex flex-wrap items-center gap-x-5 text-sm">
        {ticket.conversation_id && (
          <a
            href={`#conversations/${ticket.conversation_id}`}
            aria-label={`Read the conversation of ticket ${ticket.id}`}
            className="inline-flex min-h-11 items-center text-link underline"
          >
            Read the conversation
          </a>
        )}
        {ticket.status === "open" && step === "idle" && (
          <button
            type="button"
            onClick={() => setStep("asking")}
            aria-label={`Close ticket ${ticket.id}`}
            className={button}
          >
            Close
          </button>
        )}
        {step !== "idle" && (
          <>
            <span>Is it solved? It cannot be opened again.</span>
            <button
              type="button"
              disabled={step === "closing"}
              onClick={() => void close()}
              className={button}
            >
              Yes, close
            </button>
            <button
              type="button"
              disabled={step === "closing"}
              onClick={() => setStep("idle")}
              className={button}
            >
              Keep it open
            </button>
          </>
        )}
      </div>
    </li>
  );
}
