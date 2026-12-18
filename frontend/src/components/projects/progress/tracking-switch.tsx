"use client";

// "Use project tracking": the switch of the Progress tab, and the notes under it (off, paused, no model).
// Off = the chats of this project are not read for suggestions and the project state is not added to them.

import { useState } from "react";

import { ApiError } from "@/lib/api";
import { setTracking, type Tracking } from "@/lib/tracking";

export default function TrackingSwitch({
  projectId,
  tracking,
  onChanged,
}: {
  projectId: number;
  tracking: Tracking;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      await setTracking(projectId, !tracking.enabled);
      onChanged();
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
    setBusy(false);
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <span id="tracking-switch-label" className="text-sm font-semibold text-ink">
            Use project tracking
          </span>
          <p className="text-sm text-ink-muted">
            {tracking.enabled
              ? "Chats of this project are read in the background and updates are suggested. You decide what is kept."
              : "Off. Chats of this project are not read, and the project state is not added to them."}
          </p>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={tracking.enabled}
          aria-labelledby="tracking-switch-label"
          disabled={busy}
          onClick={() => void toggle()}
          className="inline-flex h-10 w-14 shrink-0 items-center justify-center rounded-control disabled:opacity-50"
        >
          <span
            aria-hidden="true"
            className={`relative inline-flex h-[22px] w-[38px] items-center rounded-full ${tracking.enabled ? "bg-accent" : "bg-line-strong"}`}
          >
            <span
              className={`inline-block size-4 rounded-full bg-knob transition-transform ${tracking.enabled ? "translate-x-[19px]" : "translate-x-[3px]"}`}
            />
          </span>
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-2 rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      {tracking.enabled && !tracking.provider_set && (
        <p role="status" className="mt-2 rounded-control border border-line bg-sidebar px-3 py-2 text-sm text-ink">
          No model is set up for project tracking, so nothing is suggested. Set <code className="font-mono">PROJECT_TRACKING_PROVIDER</code>{" "}
          or <code className="font-mono">MEMORY_EXTRACTION_PROVIDER</code> in <code className="font-mono">backend/.env</code>.
        </p>
      )}
      {tracking.enabled && tracking.provider_set && tracking.paused && (
        <p role="status" className="mt-2 rounded-control border border-live bg-live-soft px-3 py-2 text-sm text-ink">
          {tracking.paused_message ?? "Project tracking is paused. Try again later."}{" "}
          {tracking.paused === "daily_limit" && `(${tracking.runs_today} of ${tracking.runs_limit} readings used today.)`}
          {tracking.paused === "provider_limit" && "(The model service said its limit was reached.)"}
          {tracking.paused === "last_run_failed" && "(The last reading failed.)"}
        </p>
      )}
    </div>
  );
}
