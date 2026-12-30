export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010"
).replace(/\/+$/, "");

/** True only when the backend is up and can reach its database. */
export async function isBackendReady(signal: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/health`, {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]),
    });
    return response.ok;
  } catch {
    return false;
  }
}
