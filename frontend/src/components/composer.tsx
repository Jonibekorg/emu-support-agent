"use client";

import { useState, type KeyboardEvent } from "react";

/** The backend refuses longer messages. */
const MAX_LENGTH = 2000;

export function Composer({
  canSend,
  onSend,
}: {
  canSend: boolean;
  onSend: (message: string) => void;
}) {
  const [text, setText] = useState("");
  const message = text.trim();
  const ready = canSend && message !== "";

  function send() {
    if (!ready) return;
    onSend(message);
    setText("");
  }

  function onKeyDown(event: KeyboardEvent) {
    // isComposing: Enter can also choose a word that the keyboard suggests.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    send();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
      className="border-t border-line px-4 py-3"
    >
      <div className="mx-auto flex w-full max-w-2xl items-end gap-2">
        {/* text-base is 16px. With smaller text, an iPhone zooms into the page. */}
        <textarea
          aria-label="Your question"
          placeholder="Write your question"
          rows={1}
          maxLength={MAX_LENGTH}
          enterKeyHint="send"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          className="field-sizing-content max-h-32 min-h-11 min-w-0 flex-1 resize-none rounded-2xl border border-control bg-background px-4 py-2 text-base placeholder:text-muted"
        />
        <button
          type="submit"
          disabled={!ready}
          className="min-h-11 shrink-0 cursor-pointer rounded-2xl bg-accent px-5 font-medium text-on-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          Send
        </button>
      </div>
      {text.length >= MAX_LENGTH && (
        <p role="status" className="mx-auto mt-2 max-w-2xl text-sm">
          A message can have at most {MAX_LENGTH} characters.
        </p>
      )}
    </form>
  );
}
