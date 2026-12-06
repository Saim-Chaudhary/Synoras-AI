"use client";

// The top of the Memory page: what memory is, the on/off switch, and the numbers.

import { useState } from "react";

import { useMemoryState } from "./memory-provider";

export default function MemoryHeader() {
  const { enabled, summary, setEnabled } = useMemoryState();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    setBusy(true);
    setError(null);
    const problem = await setEnabled(!enabled);
    if (problem) setError(problem);
    setBusy(false);
  }

  const numbers = summary
    ? [
        { label: "active", value: summary.active },
        { label: "need a check", value: summary.needs_check },
        { label: "archived", value: summary.archived },
        { label: "to review", value: summary.pending_conflicts },
      ]
    : null;

  return (
    <header>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-xl">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Memory</h1>
          <p className="mt-1 text-ink-muted">Things Synoras remembers about you. It uses them to give better answers.</p>
        </div>

        <div className="flex items-center gap-3">
          <span id="memory-switch-label" className="text-sm font-medium text-ink">
            {enabled ? "Memory is on" : "Memory is off"}
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={enabled}
            aria-labelledby="memory-switch-label"
            disabled={busy}
            onClick={() => void toggle()}
            className="inline-flex h-10 w-14 shrink-0 items-center justify-center rounded-control disabled:opacity-50"
          >
            <span
              aria-hidden="true"
              className={`relative inline-flex h-7 w-12 items-center rounded-full border ${
                enabled ? "border-accent bg-accent" : "border-line-strong bg-surface"
              }`}
            >
              <span className={`inline-block size-5 rounded-full ${enabled ? "translate-x-6 bg-accent-ink" : "translate-x-1 bg-ink-muted"}`} />
            </span>
          </button>
        </div>
      </div>

      {!enabled && (
        <p role="status" className="mt-4 rounded-control border border-line-strong bg-surface px-4 py-3 text-sm text-ink">
          Memory is off. Nothing new is saved or used. Your existing memories are kept.
        </p>
      )}
      {error && (
        <p role="alert" className="mt-3 rounded-control border border-danger-line bg-danger-soft px-4 py-2 text-sm text-danger">
          {error}
        </p>
      )}

      <p className="mt-4 text-sm text-ink-muted" aria-live="polite">
        {numbers ? numbers.map((n, index) => (
          <span key={n.label}>
            {index > 0 && " · "}
            <strong className="font-semibold text-ink">{n.value}</strong> {n.label}
          </span>
        )) : "Counting..."}
      </p>
    </header>
  );
}
