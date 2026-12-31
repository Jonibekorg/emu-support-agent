/**
 * A signal that stops a request when `signal` does, or after `ms`.
 *
 * AbortSignal.any() does the same, but older iPhones do not have it, and the chat would never start.
 */
export function stopAfter(ms: number, signal: AbortSignal): AbortSignal {
  const stop = new AbortController();
  if (signal.aborted) stop.abort();
  signal.addEventListener("abort", () => stop.abort(), { once: true });
  setTimeout(() => stop.abort(), ms);
  return stop.signal;
}
