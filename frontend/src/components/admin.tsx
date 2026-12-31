"use client";

import { useCallback, useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { Conversation, Conversations } from "@/components/conversations";
import { Documents } from "@/components/documents";
import { ServerStatus, useServerStatus } from "@/components/server-status";
import { Tickets } from "@/components/tickets";
import { Usage } from "@/components/usage";
import { currentAdmin, errorText, logIn, logOut } from "@/lib/admin";

/** checking: we do not know yet if the saved login is still good. */
type Login = { state: "checking" | "out" | "failed" } | { state: "in"; email: string };

/**
 * Shows the login or the admin area. This only decides what is on the screen: the real protection
 * is in the backend, which checks the token in every request.
 */
export function Admin() {
  const server = useServerStatus();
  const [login, setLogin] = useState<Login>({ state: "checking" });
  const ready = server.status === "ready";
  const showLogin = useCallback(() => setLogin({ state: "out" }), []);

  useEffect(() => {
    if (!ready || login.state !== "checking") return;
    let closed = false;
    currentAdmin().then(
      (email) => {
        if (!closed) setLogin(email ? { state: "in", email } : { state: "out" });
      },
      () => {
        if (!closed) setLogin({ state: "failed" });
      },
    );
    return () => {
      closed = true;
    };
  }, [ready, login.state]);

  return (
    <main
      className={`mx-auto flex w-full flex-1 flex-col gap-5 px-4 py-8 ${login.state === "in" ? "max-w-2xl" : "max-w-sm"}`}
    >
      <header>
        <h1 className="text-xl font-semibold">Admin</h1>
        <p className="text-sm text-muted">EMU Express support assistant (student project)</p>
        <ServerStatus {...server} />
      </header>
      {login.state === "in" ? (
        <LoggedIn email={login.email} onLogout={showLogin} />
      ) : login.state === "out" ? (
        <LoginForm onLogin={(email) => setLogin({ state: "in", email })} />
      ) : login.state === "failed" ? (
        <div role="alert">
          <p>We could not check your login.</p>
          <button
            type="button"
            onClick={() => setLogin({ state: "checking" })}
            className="min-h-11 cursor-pointer font-medium underline"
          >
            Try again
          </button>
        </div>
      ) : null}
    </main>
  );
}

function LoginForm({ onLogin }: { onLogin: (email: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await logIn(email, password));
    } catch (problem) {
      setError(errorText(problem));
      setBusy(false);
    }
  }

  // text-base is 16px. With smaller text, an iPhone zooms into the page.
  const input = "min-h-11 rounded-xl border border-control bg-background px-3 text-base";
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <label className="flex flex-col gap-1">
        Email
        <input
          type="email"
          autoComplete="username"
          required
          maxLength={254}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className={input}
        />
      </label>
      <label className="flex flex-col gap-1">
        Password
        <input
          type="password"
          autoComplete="current-password"
          required
          maxLength={200}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={input}
        />
      </label>
      {error && (
        <p role="alert" className="rounded-xl border border-danger px-3 py-2">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="min-h-11 cursor-pointer rounded-xl bg-accent px-5 font-medium text-on-accent disabled:cursor-not-allowed disabled:opacity-50"
      >
        {busy ? "Logging in…" : "Log in"}
      </button>
    </form>
  );
}

function LoggedIn({ email, onLogout }: { email: string; onLogout: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function leave() {
    setBusy(true);
    setError("");
    try {
      await logOut();
      onLogout();
    } catch (problem) {
      setError(errorText(problem));
      setBusy(false);
    }
  }

  return (
    <>
      <section className="flex flex-wrap items-center justify-between gap-x-4 border-y border-line py-1 text-sm">
        <p className="wrap-anywhere">{email}</p>
        <button
          type="button"
          disabled={busy}
          onClick={() => void leave()}
          className="min-h-11 cursor-pointer font-medium underline disabled:opacity-50"
        >
          Log out
        </button>
        {error && (
          <p role="alert" className="w-full">
            You are still logged in. {error}
          </p>
        )}
      </section>
      <Pages onLoggedOut={onLogout} />
    </>
  );
}

const PAGES = [
  { name: "documents", label: "Documents" },
  { name: "conversations", label: "Conversations" },
  { name: "tickets", label: "Tickets" },
  { name: "usage", label: "Usage" },
];

/**
 * The open page is in the address after the #, for example /admin#conversations/<id>. So a reload
 * and the back button work, and after a logout nothing of the customers stays in the page.
 */
function Pages({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [hashPage, id] = useSyncExternalStore(watchHash, readHash, () => "").split("/");
  const page = PAGES.some((one) => one.name === hashPage) ? hashPage : "documents";
  return (
    <>
      <nav aria-label="Admin pages" className="flex flex-wrap gap-x-4 text-sm sm:text-base">
        {PAGES.map((one) => (
          <a
            key={one.name}
            href={`#${one.name}`}
            aria-current={page === one.name ? "page" : undefined}
            className="inline-flex min-h-11 items-center border-b-2 border-transparent text-link aria-[current=page]:border-link aria-[current=page]:font-semibold"
          >
            {one.label}
          </a>
        ))}
      </nav>
      {page === "documents" && <Documents onLoggedOut={onLoggedOut} />}
      {page === "conversations" &&
        (id ? (
          <Conversation key={id} id={id} onLoggedOut={onLoggedOut} />
        ) : (
          <Conversations onLoggedOut={onLoggedOut} />
        ))}
      {page === "tickets" && <Tickets onLoggedOut={onLoggedOut} />}
      {page === "usage" && <Usage onLoggedOut={onLoggedOut} />}
    </>
  );
}

function watchHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function readHash(): string {
  return window.location.hash.slice(1);
}
