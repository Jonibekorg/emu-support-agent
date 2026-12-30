import { ServerStatus } from "@/components/server-status";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center gap-4 px-5 py-12">
      <h1 className="text-3xl font-semibold tracking-tight">
        EMU Express support assistant
      </h1>
      <p className="leading-7 opacity-80">
        Ask about delivery prices, times, packaging and returns. The chat is
        coming soon.
      </p>
      <ServerStatus />
      <p className="text-sm leading-6 opacity-70">
        Student project. Not an official EMU Express service.
      </p>
    </main>
  );
}
