"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { errorText, isLoggedOut } from "@/lib/admin";
import {
  addFile,
  addWebPage,
  deleteDocument,
  listDocuments,
  type Added,
  type AdminDocument,
} from "@/lib/documents";

const REFRESH_EVERY_MS = 3_000;
/** The backend refuses larger files too. This only saves the admin a long upload. */
const MAX_FILE_MB = 20;

export function Documents({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [documents, setDocuments] = useState<AdminDocument[] | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setDocuments(await listDocuments());
      setError("");
    } catch (problem) {
      if (isLoggedOut(problem)) onLoggedOut();
      else setError(errorText(problem));
    }
  }, [onLoggedOut]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- it changes only after the answer
    void refresh();
  }, [refresh]);

  // Only while the AI part of a document is still running. A new list starts the next round.
  const waiting = documents?.some((one) => one.status === "processing") ?? false;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void refresh(), REFRESH_EVERY_MS);
    return () => clearInterval(timer);
  }, [waiting, refresh]);

  return (
    <>
      <AddDocument onAdded={refresh} onLoggedOut={onLoggedOut} />
      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">Documents</h2>
        {error && (
          <div role="alert">
            <p>{error}</p>
            <button
              type="button"
              onClick={() => void refresh()}
              className="min-h-11 cursor-pointer font-medium underline"
            >
              Try again
            </button>
          </div>
        )}
        {!documents && !error && <p className="text-muted">Loading…</p>}
        {documents?.length === 0 && (
          <p className="text-muted">
            No documents yet. Until you add one, the chat can only open tickets.
          </p>
        )}
        <ul>
          {documents?.map((one) => (
            <DocumentItem
              key={one.id}
              document={one}
              onDeleted={refresh}
              onLoggedOut={onLoggedOut}
            />
          ))}
        </ul>
      </section>
    </>
  );
}

type Kind = "file" | "url" | "text";
const KINDS: { kind: Kind; label: string }[] = [
  { kind: "file", label: "File" },
  { kind: "url", label: "Web page" },
  { kind: "text", label: "Text" },
];

function AddDocument({
  onAdded,
  onLoggedOut,
}: {
  onAdded: () => Promise<void>;
  onLoggedOut: () => void;
}) {
  const [kind, setKind] = useState<Kind>("file");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; bad: boolean } | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    setMessage(null);
    try {
      const added = await add(kind, values);
      form.reset();
      setMessage({
        text: added.is_new
          ? `"${added.name}" was added. It is ready in a moment.`
          : `Nothing was added: the same text is already saved as "${added.name}".`,
        bad: false,
      });
      await onAdded();
    } catch (problem) {
      if (isLoggedOut(problem)) return onLoggedOut();
      const text = problem instanceof TooLargeError ? problem.message : errorText(problem);
      setMessage({ text, bad: true });
    }
    setBusy(false);
  }

  // text-base is 16px. With smaller text, an iPhone zooms into the page.
  const input = "min-h-11 w-full rounded-xl border border-control bg-background px-3 py-2 text-base";
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">Add a document</h2>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <fieldset disabled={busy} className="flex flex-wrap gap-x-5">
          <legend className="sr-only">Kind of document</legend>
          {KINDS.map((one) => (
            <label key={one.kind} className="flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="radio"
                name="kind"
                checked={kind === one.kind}
                onChange={() => {
                  setKind(one.kind);
                  setMessage(null);
                }}
                className="size-4 accent-accent"
              />
              {one.label}
            </label>
          ))}
        </fieldset>
        {kind === "file" && (
          <label className="flex flex-col gap-1">
            PDF or text file, at most {MAX_FILE_MB} MB
            <input
              key="file"
              type="file"
              name="file"
              accept=".pdf,.txt,.md,application/pdf,text/plain"
              required
              className={input}
            />
          </label>
        )}
        {kind === "url" && (
          <label className="flex flex-col gap-1">
            Address of a page or a PDF. If a page has several languages, add only one.
            <input
              key="url"
              type="url"
              name="url"
              placeholder="https://"
              maxLength={2000}
              required
              className={input}
            />
          </label>
        )}
        {kind === "text" && (
          <>
            <label className="flex flex-col gap-1">
              Name
              <input key="name" name="name" maxLength={200} required className={input} />
            </label>
            <label className="flex flex-col gap-1">
              Text
              <textarea name="text" rows={6} required className={input} />
            </label>
          </>
        )}
        <button
          type="submit"
          disabled={busy}
          className="min-h-11 cursor-pointer self-start rounded-xl bg-accent px-5 font-medium text-on-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? "Reading the document…" : "Add"}
        </button>
        {message && (
          <p
            role={message.bad ? "alert" : "status"}
            className={`rounded-xl border px-3 py-2 wrap-anywhere ${message.bad ? "border-danger" : "border-line bg-soft"}`}
          >
            {message.text}
          </p>
        )}
      </form>
    </section>
  );
}

class TooLargeError extends Error {}

function add(kind: Kind, values: FormData): Promise<Added> {
  if (kind === "url") return addWebPage(String(values.get("url")));
  if (kind === "text") {
    return addFile(String(values.get("name")), new Blob([String(values.get("text"))]));
  }
  const file = values.get("file") as File;
  if (file.size > MAX_FILE_MB * 1024 * 1024) {
    throw new TooLargeError(`The file is larger than ${MAX_FILE_MB} MB.`);
  }
  return addFile(file.name, file);
}

const TYPE = { pdf: "PDF", text: "Text", url: "Web page" };

function DocumentItem({
  document,
  onDeleted,
  onLoggedOut,
}: {
  document: AdminDocument;
  onDeleted: () => Promise<void>;
  onLoggedOut: () => void;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "deleting">("idle");
  const [error, setError] = useState("");
  const { status, passages } = document;

  async function remove() {
    setStep("deleting");
    setError("");
    try {
      await deleteDocument(document.id);
    } catch (problem) {
      if (isLoggedOut(problem)) return onLoggedOut();
      setError(errorText(problem));
    }
    await onDeleted();
    setStep("idle");
  }

  const button = "min-h-11 cursor-pointer font-medium underline disabled:opacity-50";
  return (
    <li className="flex flex-col gap-1 border-t border-line py-3">
      <p className="font-medium wrap-anywhere">{document.name}</p>
      <p className="text-sm text-muted">
        {TYPE[document.source_type]} · added {new Date(document.created_at).toLocaleDateString("en-GB")}
        {document.source_url && (
          <>
            {" · "}
            <a
              href={document.source_url}
              target="_blank"
              rel="noreferrer"
              className="text-link underline wrap-anywhere"
            >
              {document.source_url}
            </a>
          </>
        )}
      </p>
      <p className="text-sm">
        {status === "ready" && `Ready: ${passages} ${passages === 1 ? "passage" : "passages"}`}
        {status === "processing" && "Preparing for search…"}
        {status === "failed" && `Failed: ${document.error}`}
      </p>
      {error && <p role="alert">{error}</p>}
      {step === "idle" ? (
        <button
          type="button"
          onClick={() => setStep("asking")}
          aria-label={`Delete ${document.name}`}
          className={`self-start text-sm ${button}`}
        >
          Delete
        </button>
      ) : (
        <div className="flex flex-wrap items-center gap-x-5 text-sm">
          <span>Delete it? The chat stops using it at once.</span>
          <button
            type="button"
            disabled={step === "deleting"}
            onClick={() => void remove()}
            className={`text-danger ${button}`}
          >
            Yes, delete
          </button>
          <button
            type="button"
            disabled={step === "deleting"}
            onClick={() => setStep("idle")}
            className={button}
          >
            Keep it
          </button>
        </div>
      )}
    </li>
  );
}
