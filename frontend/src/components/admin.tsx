"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ServerStatus, useServerStatus } from "@/components/server-status";
import { AdminError, currentAdmin, logIn, logOut } from "@/lib/admin";
import { problemText } from "@/lib/chat";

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
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-5 px-4 py-8">
      <header>
        <h1 className="text-xl font-semibold">Admin</h1>
        <p className="text-sm text-muted">EMU Express support assistant (student project)</p>
        <ServerStatus {...server} />
      </header>
      {login.state === "in" ? (
        <LoggedIn email={login.email} onLogout={() => setLogin({ state: "out" })} />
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
    <section className="flex flex-col items-start gap-4">
      <p className="wrap-anywhere">
        You are logged in as <strong>{email}</strong>.
      </p>
      <p className="text-muted">
        The pages for documents, conversations, tickets and usage come next.
      </p>
      {error && <p role="alert">You are still logged in. {error}</p>}
      <button
        type="button"
        disabled={busy}
        onClick={() => void leave()}
        className="min-h-11 cursor-pointer rounded-xl border border-control px-5 font-medium disabled:opacity-50"
      >
        Log out
      </button>
    </section>
  );
}

function errorText(error: unknown): string {
  return problemText(error instanceof AdminError ? error.problem : { code: "unavailable" });
}
