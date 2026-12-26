"use client";

// A small bar chart in plain HTML: one series, so one color and no legend. Each bar has its value
// written beside it, and the same numbers can be shown as a table (a switch above the chart).

import { useState } from "react";

export type Bar = { label: string; value: number; text: string; detail: string };

export default function BarChart({ title, valueName, bars }: { title: string; valueName: string; bars: Bar[] }) {
  const [asTable, setAsTable] = useState(false);
  const max = Math.max(...bars.map((bar) => bar.value), 0);

  return (
    <section className="min-w-0 rounded-card border border-line bg-raised p-4" aria-label={title}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">{title}</h2>
        <button
          type="button"
          aria-pressed={asTable}
          onClick={() => setAsTable(!asTable)}
          className="min-h-10 shrink-0 rounded-control px-2 text-sm text-ink-muted hover:bg-surface-hover hover:text-ink"
        >
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>
      {bars.length === 0 ? (
        <p className="py-4 text-sm text-ink-muted">Nothing to show.</p>
      ) : asTable ? (
        <table className="mt-2 w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-ink-muted">
              <th scope="col" className="py-1 pr-2 font-medium">Item</th>
              <th scope="col" className="py-1 text-right font-medium">{valueName}</th>
            </tr>
          </thead>
          <tbody>
            {bars.map((bar) => (
              <tr key={bar.label} className="border-b border-line last:border-0">
                <th scope="row" className="break-all py-1.5 pr-2 text-left font-normal text-ink">{bar.label}</th>
                <td className="whitespace-nowrap py-1.5 text-right tabular-nums text-ink">{bar.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <ul className="mt-2 max-h-64 space-y-2 overflow-y-auto">
          {bars.map((bar) => (
            <li key={bar.label} title={bar.detail} className="text-sm">
              <div className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 truncate text-ink">{bar.label}</span>
                <span className="shrink-0 tabular-nums text-ink-muted">{bar.text}</span>
              </div>
              <div aria-hidden="true" className="mt-1 h-2 rounded-r bg-surface-hover">
                <div className="h-2 rounded-r bg-accent" style={{ width: `${max > 0 ? Math.max((bar.value / max) * 100, bar.value > 0 ? 1 : 0) : 0}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
