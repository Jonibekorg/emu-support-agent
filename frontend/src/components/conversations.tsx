"use client";

import { useCallback, useState } from "react";
import { dateAndTime, LoadState, ShowMore, useAdminData } from "@/components/admin-data";
import { Answer, SourceItem } from "@/components/answer";
import { listConversations, readConversation, type SavedMessage } from "@/lib/admin-pages";
import { newExchange } from "@/lib/chat";

const firstPage = () => listConversations();

export function Conversations({ onLoggedOut }: { onLoggedOut: () => void }) {
  const { data, setData, error, reload } = useAdminData(firstPage, onLoggedOut);
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">Conversations</h2>
      <LoadState loading={!data} error={error} onRetry={() => void reload()} />
      {data?.items.length === 0 && <p className="text-muted">Nobody has asked anything yet.</p>}
      <ul>
        {data?.items.map((one) => (
          <li key={one.id} className="border-t border-line">
            <a href={`#conversations/${one.id}`} className="block py-3 hover:bg-soft">
              <span className="line-clamp-2 font-medium wrap-anywhere">{one.first_question}</span>
              <span className="block text-sm text-muted">
                {dateAndTime(one.last_message_at)} · {one.questions}{" "}
                {one.questions === 1 ? "question" : "questions"}
                {one.ticket_status && ` · ticket ${one.ticket_status}`}
              </span>
              {!one.answered && (
                <span className="block text-sm text-danger">The last question has no answer</span>
              )}
            </a>
          </li>
        ))}
      </ul>
      {data && (
        <ShowMore
          page={data}
          load={listConversations}
          onLoaded={(more) => setData({ ...more, items: [...data.items, ...more.items] })}
          onLoggedOut={onLoggedOut}
        />
      )}
    </section>
  );
}

export function Conversation({ id, onLoggedOut }: { id: string; onLoggedOut: () => void }) {
  const load = useCallback(() => readConversation(id), [id]);
  const { data, error, reload } = useAdminData(load, onLoggedOut);
  return (
    <section className="flex flex-col gap-5">
      <div>
        <a href="#conversations" className="inline-flex min-h-11 items-center text-link underline">
          All conversations
        </a>
        <h2 className="text-lg font-semibold">Conversation</h2>
        {data?.tickets.map((ticket) => (
          <p key={ticket.id} className="text-sm wrap-anywhere">
            Ticket {ticket.id} is {ticket.status}. Contact: {ticket.contact ?? "none"}
          </p>
        ))}
      </div>
      <LoadState loading={!data} error={error} onRetry={() => void reload()} />
      {data?.messages.map((message, index) =>
        message.role === "user" ? (
          <Question
            key={message.id}
            message={message}
            answered={data.messages[index + 1]?.role === "assistant"}
          />
        ) : (
          <SavedAnswer key={message.id} message={message} />
        ),
      )}
    </section>
  );
}

function Question({ message, answered }: { message: SavedMessage; answered: boolean }) {
  return (
    <div className="flex flex-col gap-1">
      <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-accent px-4 py-2 whitespace-pre-wrap text-on-accent wrap-anywhere">
        <span className="sr-only">Customer: </span>
        {message.content}
      </p>
      <p className="self-end text-sm text-muted">{dateAndTime(message.created_at)}</p>
      {!answered && (
        <p className="text-sm text-danger">
          No answer was saved: it failed, the customer left, or it is still being written.
        </p>
      )}
    </div>
  );
}

/** Looks like in the chat, plus the passages that the assistant found but did not use. */
function SavedAnswer({ message }: { message: SavedMessage }) {
  const [open, setOpen] = useState<number | null>(null);
  const { passages } = message;
  const unused = passages.filter((passage) => !passage.cited);
  const exchange = {
    ...newExchange(message.id, ""),
    state: "done" as const,
    text: message.content,
    sources: passages,
    cited: passages.filter((passage) => passage.cited).map((passage) => passage.number),
  };
  return (
    <div className="flex flex-col gap-1">
      <Answer exchange={exchange} />
      {unused.length > 0 && (
        <details>
          <summary className="min-h-11 cursor-pointer content-center text-sm text-muted">
            Found but not cited ({unused.length})
          </summary>
          <ul>
            {unused.map((passage) => (
              <SourceItem
                key={passage.number}
                source={passage}
                open={open === passage.number}
                onToggle={() => setOpen(open === passage.number ? null : passage.number)}
              />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
