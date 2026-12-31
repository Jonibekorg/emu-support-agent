"use client";

import { useEffect, useState } from "react";
import { isBackendReady } from "@/lib/api";

type Status = "checking" | "waking" | "ready" | "failed";

const SHOW_WAKING_AFTER_MS = 2_000;
const RETRY_EVERY_MS = 3_000;
const GIVE_UP_AFTER_MS = 120_000;

const TEXT: Record<Status, string> = {
  checking: "Connecting…",
  waking: "The server is waking up. This can take up to a minute…",
  ready: "Online",
  failed: "The server is not answering.",
};

const DOT: Record<Status, string> = {
  checking: "bg-zinc-400 animate-pulse",
  waking: "bg-amber-500 animate-pulse",
  ready: "bg-emerald-600",
  failed: "bg-red-600",
};

/** Render's free server sleeps when idle, so keep asking until it wakes up. */
export function useServerStatus() {
  const [status, setStatus] = useState<Status>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const stop = new AbortController();
    const wakingTimer = setTimeout(
      () => setStatus((now) => (now === "checking" ? "waking" : now)),
      SHOW_WAKING_AFTER_MS,
    );

    async function waitForServer() {
      const deadline = Date.now() + GIVE_UP_AFTER_MS;
      while (!stop.signal.aborted) {
        const ready = await isBackendReady(stop.signal);
        if (stop.signal.aborted) return;
        if (ready || Date.now() > deadline) {
          clearTimeout(wakingTimer);
          setStatus(ready ? "ready" : "failed");
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, RETRY_EVERY_MS));
      }
    }

    void waitForServer();
    return () => {
      stop.abort();
      clearTimeout(wakingTimer);
    };
  }, [attempt]);

  function retry() {
    setStatus("checking");
    setAttempt((n) => n + 1);
  }

  return { status, retry };
}

export function ServerStatus({ status, retry }: { status: Status; retry: () => void }) {
  return (
    <div role="status" className="flex items-center gap-2 text-sm">
      <span aria-hidden className={`size-2.5 shrink-0 rounded-full ${DOT[status]}`} />
      <span>{TEXT[status]}</span>
      {status === "failed" && (
        <button
          type="button"
          onClick={retry}
          className="min-h-11 cursor-pointer px-2 font-medium underline"
        >
          Try again
        </button>
      )}
    </div>
  );
}
