"use client";

// The top of the Memory page: what memory is, the on/off switch, and the numbers.

import { useState } from "react";

import { useMemoryState } from "./memory-provider";
import MemorySwitch from "./memory-switch";

export default function MemoryHeader() {
  const { enabled, summary } = useMemoryState();
  const [error, setError] = useState<string | null>(null);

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
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 max-w-xl">
          <h1 className="text-3xl font-bold text-ink">Memory</h1>
          <p className="mt-1.5 text-ink-muted">Things Synoras remembers about you. It uses them to give better answers.</p>
        </div>

        <MemorySwitch onError={setError} />
      </div>

      {!enabled && (
        <p role="status" className="mt-4 rounded-card border border-line bg-sidebar px-4 py-3 text-sm text-ink">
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
