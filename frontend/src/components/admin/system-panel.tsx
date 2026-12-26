"use client";

// Health, background jobs and recent errors (FR-26). Loaded again every 15 seconds while the tab
// is visible, and with the Refresh button.

import { useCallback, useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { AlertIcon, CheckIcon } from "@/components/icons";
import { getSystemStatus, type SystemStatus } from "@/lib/admin";
import { formatCost, formatDateTime, formatSeconds } from "@/lib/format";

const REFRESH_MS = 15000;

function gigabytes(bytes: number): string {
  return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
}

// Never color alone: an icon and a word as well.
function State({ name, good, yes, no, detail }: { name: string; good: boolean; yes: string; no: string; detail?: string }) {
  return (
    <li className="rounded-card border border-line bg-raised p-3">
      <p className="text-sm text-ink-muted">{name}</p>
      <p className={`mt-1 flex items-center gap-1.5 font-semibold ${good ? "text-success" : "text-danger"}`}>
        {good ? <CheckIcon className="size-4" /> : <AlertIcon className="size-4" />}
        {good ? yes : no}
      </p>
      {detail && <p className="mt-1 break-words text-sm text-ink-muted">{detail}</p>}
    </li>
  );
}

export default function SystemPanel() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [updated, setUpdated] = useState<Date | null>(null);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      setStatus(await getSystemStatus());
      setUpdated(new Date());
      setProblem(null);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(() => void load(), 0);
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-muted">
          {updated ? `Updated ${updated.toLocaleTimeString()}. Refreshes every 15 seconds.` : "Loading..."}
        </p>
        <button type="button" disabled={busy} onClick={() => void load()} className={buttonClass("secondary")}>
          {busy ? "Refreshing..." : "Refresh"}
        </button>
      </div>
      {problem && <p role="alert" className="mt-3 rounded-card border border-danger-line bg-danger-soft p-3 text-danger">{problem}</p>}
      {status && (
        <>
          <ul className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <State name="Worker" good={status.worker_online} yes="Online" no="Not answering" detail={status.worker_online ? "Runs indexing, memory and tracking jobs" : "It may be busy with a long job, or not running"} />
            <State name="Database" good={status.database} yes="Reachable" no="Not reachable" />
            <State name="Redis" good={status.redis} yes="Reachable" no="Not reachable" detail={status.queue_length === null ? undefined : `${status.queue_length} jobs waiting`} />
            <State name="Ollama" good={status.ollama} yes="Reachable" no="Not reachable" detail={status.ollama_models.join(", ") || "No models"} />
            <State name="Groq" good={status.groq_configured} yes="Configured" no="Not configured" />
            <State name="OpenRouter" good={status.openrouter_configured} yes="Configured" no="Not configured" />
            <State name="Tavily (web search)" good={status.tavily_configured} yes="Configured" no="Not configured" />
            <li className="rounded-card border border-line bg-raised p-3">
              <p className="text-sm text-ink-muted">Today</p>
              <p className="mt-1 font-semibold text-ink">
                {status.calls_today} calls, {formatCost(status.cost_today)}
              </p>
              <p className="mt-1 text-sm text-ink-muted">
                {status.users_total} accounts
                {status.disk_free_bytes !== null && status.disk_total_bytes !== null &&
                  `, ${gigabytes(status.disk_free_bytes)} free of ${gigabytes(status.disk_total_bytes)}`}
              </p>
            </li>
          </ul>

          <h2 className="mt-8 text-lg font-semibold text-ink">Background jobs (last 50)</h2>
          <p className="mt-1 text-sm text-ink-muted">
            {Object.entries(status.job_counts).map(([name, count]) => `${count} ${name}`).join(", ") || "No job has run yet."}
          </p>
          {status.jobs.length > 0 && (
            <ul className="mt-2 max-h-96 overflow-y-auto border-y border-line text-sm" tabIndex={0} aria-label="Background jobs">
              {status.jobs.map((job) => (
                <li key={job.job_id} className="flex flex-wrap justify-between gap-x-4 border-b border-line py-2 last:border-0">
                  <span className="min-w-0 break-all text-ink">
                    {job.task_name}{" "}
                    <span className={job.status === "failed" ? "font-semibold text-danger" : "text-ink-muted"}>
                      {job.status}
                      {job.error ? ` (${job.error})` : ""}
                    </span>
                  </span>
                  <span className="text-ink-muted">
                    {formatDateTime(job.started_at)}
                    {job.seconds !== null && `, ${formatSeconds(job.seconds)}`}
                  </span>
                </li>
              ))}
            </ul>
          )}

          <h2 className="mt-8 text-lg font-semibold text-ink">Recent errors (last 50)</h2>
          {status.errors.length === 0 ? (
            <p className="mt-1 text-sm text-ink-muted">No errors recorded.</p>
          ) : (
            <ul className="mt-2 max-h-96 overflow-y-auto border-y border-line text-sm" tabIndex={0} aria-label="Recent errors">
              {status.errors.map((error) => (
                <li key={error.event_id} className="flex flex-wrap justify-between gap-x-4 border-b border-line py-2 last:border-0">
                  <span className="min-w-0 break-all text-ink">
                    <span className="font-semibold text-danger">{error.message}</span> in {error.location}
                  </span>
                  <span className="text-ink-muted">{formatDateTime(error.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </>
  );
}
