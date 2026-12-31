"use client";

import { useCallback, useEffect, useState } from "react";
import { errorText, isLoggedOut } from "@/lib/admin";
import type { Page } from "@/lib/admin-pages";

/** Loads something for an admin page. `load` must stay the same function between renders. */
export function useAdminData<T>(load: () => Promise<T>, onLoggedOut: () => void) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setData(await load());
      setError("");
    } catch (problem) {
      if (isLoggedOut(problem)) onLoggedOut();
      else setError(errorText(problem));
    }
  }, [load, onLoggedOut]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- it changes only after the answer
    void reload();
  }, [reload]);

  return { data, setData, error, reload };
}

/** What the page shows while there is no data yet, or when loading failed. */
export function LoadState({
  loading,
  error,
  onRetry,
}: {
  loading: boolean;
  error: string;
  onRetry: () => void;
}) {
  if (error) {
    return (
      <div role="alert">
        <p>{error}</p>
        <button
          type="button"
          onClick={onRetry}
          className="min-h-11 cursor-pointer font-medium underline"
        >
          Try again
        </button>
      </div>
    );
  }
  return loading ? <p className="text-muted">Loading…</p> : null;
}

/** The button under a long list. */
export function ShowMore<T>({
  page,
  load,
  onLoaded,
  onLoggedOut,
}: {
  page: Page<T>;
  load: (before: number) => Promise<Page<T>>;
  onLoaded: (more: Page<T>) => void;
  onLoggedOut: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { next } = page;
  if (next === null) return null;

  async function showMore(before: number) {
    setBusy(true);
    setError("");
    try {
      onLoaded(await load(before));
    } catch (problem) {
      if (isLoggedOut(problem)) return onLoggedOut();
      setError(errorText(problem));
    }
    setBusy(false);
  }

  return (
    <div>
      {error && <p role="alert">{error}</p>}
      <button
        type="button"
        disabled={busy}
        onClick={() => void showMore(next)}
        className="min-h-11 cursor-pointer font-medium underline disabled:opacity-50"
      >
        {busy ? "Loading…" : "Show older"}
      </button>
    </div>
  );
}

export function dateAndTime(iso: string): string {
  return new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}
