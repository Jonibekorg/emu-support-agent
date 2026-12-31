"use client";

import { LoadState, useAdminData } from "@/components/admin-data";
import { readUsage } from "@/lib/admin-pages";
import { waitText } from "@/lib/chat";

const number = new Intl.NumberFormat("en-GB");
// One question costs less than a cent, so two digits would show $0.00.
const dollars = (value: number) => `$${value.toFixed(4)}`;
// The day has no time. Without UTC it could become the day before.
const dayName = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

export function Usage({ onLoggedOut }: { onLoggedOut: () => void }) {
  const { data, error, reload } = useAdminData(readUsage, onLoggedOut);
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-semibold">Usage</h2>
      <LoadState loading={!data} error={error} onRetry={() => void reload()} />
      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Meter
              label="Cost today"
              value={data.today.cost_usd}
              max={data.today.max_cost_usd}
              text={`${dollars(data.today.cost_usd)} of $${data.today.max_cost_usd.toFixed(2)}`}
            />
            <Meter
              label="AI calls today"
              value={data.today.ai_calls}
              max={data.today.max_ai_calls}
              text={`${number.format(data.today.ai_calls)} of ${number.format(data.today.max_ai_calls)}`}
            />
          </div>
          <p className="text-sm">
            {data.today.has_room
              ? "The chat is open."
              : "The limit for today is reached: the chat refuses new questions."}{" "}
            The next day starts {waitText(data.today.resets_in_s)}.
          </p>
          <div
            tabIndex={0}
            role="region"
            aria-label="Usage per day"
            className="overflow-x-auto"
          >
            <table className="w-full text-right text-sm whitespace-nowrap tabular-nums">
              <thead className="text-muted">
                <tr>
                  {["Day", "Questions", "AI calls", "Tokens in", "Tokens out", "Cost", "Per call"].map(
                    (title) => (
                      <th
                        key={title}
                        scope="col"
                        className="py-2 pl-4 font-medium first:pl-0 first:text-left"
                      >
                        {title}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {data.days.map((one) => (
                  <tr key={one.day} className="border-t border-line">
                    <th scope="row" className="py-2 text-left font-medium">
                      {dayName.format(new Date(one.day))}
                    </th>
                    <td className="pl-4">{number.format(one.questions)}</td>
                    <td className="pl-4">{number.format(one.ai_calls)}</td>
                    <td className="pl-4">{number.format(one.input_tokens)}</td>
                    <td className="pl-4">{number.format(one.output_tokens)}</td>
                    <td className="pl-4">{dollars(one.cost_usd)}</td>
                    <td className="pl-4">
                      {one.average_call_ms === null
                        ? "–"
                        : `${(one.average_call_ms / 1000).toFixed(1)} s`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-muted">
            A day starts at midnight in California, like Google&apos;s free limit. The cost is an
            estimate at the paid list price and includes adding documents. AI calls are without the
            ones for search. The chat closes a little before 100%, because it reserves the highest
            possible cost of every answer.
          </p>
        </>
      )}
    </section>
  );
}

function Meter({
  label,
  value,
  max,
  text,
}: {
  label: string;
  value: number;
  max: number;
  text: string;
}) {
  const percent = max > 0 ? Math.min(100, (value / max) * 100) : 100;
  return (
    <div>
      <p className="text-sm text-muted">{label}</p>
      <p className="text-lg font-semibold">{text}</p>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(percent)}
        aria-valuetext={text}
        className="mt-1 h-2 overflow-hidden rounded-full border border-control bg-soft"
      >
        <div className="h-full bg-link" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
