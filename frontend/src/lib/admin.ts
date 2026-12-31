/** Login of the admins. The addresses are described at the top of backend/app/api/admin.py. */

import { stopAfter } from "./abort";
import { API_URL } from "./api";
import { problemText, readProblem, type Problem } from "./chat";

// sessionStorage: the browser forgets the token when the tab is closed.
// Not a cookie: the backend is another site, and many phones block cookies between sites.
const TOKEN_KEY = "admin-token";
// The backend may need 2 minutes to load a slow web page.
const MAX_WAIT_MS = 180_000;

/** The backend did not do what we asked. "not_logged_in" means: show the login again. */
export class AdminError extends Error {
  constructor(readonly problem: Problem) {
    super(problem.code);
  }
}

export function errorText(error: unknown): string {
  return problemText(error instanceof AdminError ? error.problem : { code: "unavailable" });
}

export function isLoggedOut(error: unknown): boolean {
  return error instanceof AdminError && error.problem.code === "not_logged_in";
}

/** Returns the email of the admin. */
export async function logIn(email: string, password: string): Promise<string> {
  const response = await request("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const session = await response.json();
  sessionStorage.setItem(TOKEN_KEY, session.token);
  return session.email;
}

/** Returns the email of the admin, or null if nobody is logged in. */
export async function currentAdmin(): Promise<string | null> {
  if (!sessionStorage.getItem(TOKEN_KEY)) return null;
  try {
    return (await (await adminRequest("/me")).json()).email;
  } catch (error) {
    if (isLoggedOut(error)) return null;
    throw error;
  }
}

/** Ends the session in the backend too, so a copy of the token is worth nothing. */
export async function logOut(): Promise<void> {
  try {
    await adminRequest("/logout", { method: "POST" });
  } catch (error) {
    // The session was already over: that is what we want.
    if (isLoggedOut(error)) return;
    throw error;
  }
  sessionStorage.removeItem(TOKEN_KEY);
}

/** A request with the token of the admin. */
export async function adminRequest(path: string, options: RequestInit = {}): Promise<Response> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${sessionStorage.getItem(TOKEN_KEY)}`);
  try {
    return await request(path, { ...options, headers });
  } catch (error) {
    if (isLoggedOut(error)) sessionStorage.removeItem(TOKEN_KEY);
    throw error;
  }
}

async function request(path: string, options: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/admin${path}`, {
      ...options,
      cache: "no-store",
      signal: stopAfter(MAX_WAIT_MS, new AbortController().signal),
    });
  } catch {
    throw new AdminError({ code: "no_connection" });
  }
  if (!response.ok) throw new AdminError(await readProblem(response));
  return response;
}
