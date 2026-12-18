"use client";

// The project state: where the project is, written only from accepted items and the task board
// (decisions A75). Built so far, left to do, key decisions, tech and how it was built.

import { useCallback, useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { getState, refreshState, type ProjectState } from "@/lib/tracking";
import { useLoad } from "@/lib/use-load";

const SECTIONS: { key: "built" | "left" | "decisions" | "tech"; title: string; empty: string }[] = [
  { key: "built", title: "Built so far", empty: "Nothing is marked done yet." },
  { key: "left", title: "Left to do", empty: "No open tasks." },
  { key: "decisions", title: "Key decisions", empty: "No decision accepted yet." },
  { key: "tech", title: "Tech and how we built it", empty: "No tool or solution accepted yet." },
];
const POLL_MS = 4000;
const MAX_POLLS = 5;

// version changes after every accept, edit or delete on the page.
export default function StateCard({ projectId, version, enabled }: { projectId: number; version: number; enabled: boolean }) {
  const [data, setData] = useState<{ state: ProjectState; at: number } | null>(null);
  const [polls, setPolls] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    void version;
    try {
      setData({ state: await getState(projectId), at: Date.now() });
      setPolls(0);
      setError(null);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
  }, [projectId, version]);
  useLoad(load);

  // The nicer version is written in the background: look a few times, then stop (never a permanent loop).
  const refreshing = data?.state.refreshing ?? false;
  useEffect(() => {
    if (!refreshing || polls >= MAX_POLLS) return;
    const timer = setTimeout(async () => {
      try {
        setData({ state: await getState(projectId), at: Date.now() });
      } catch {
        // try again on the next tick
      }
      setPolls((n) => n + 1);
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [refreshing, polls, projectId]);

  async function refresh() {
    setBusy(true);
    setError(null);
    try {
      setData({ state: await refreshState(projectId), at: Date.now() });
      setPolls(0);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
    setBusy(false);
  }

  const state = data?.state;
  return (
    <section aria-labelledby="project-state-title" className="tracking-card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="project-state-title" className="text-base font-semibold text-ink">
            Project state
          </h2>
          <p className="text-xs text-ink-muted" aria-live="polite">
            {state?.generated_at && data ? `Updated ${timeAgo(state.generated_at, data.at)}` : "Not written yet"}
            {state && ` · ${state.method === "model" ? "written by the model from the items below" : "made from the items below"}`}
            {refreshing && " · a clearer version is being written"}
          </p>
        </div>
        <button type="button" disabled={busy} onClick={() => void refresh()} className={buttonClass("secondary")}>
          {busy ? "Refreshing..." : "Refresh"}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-2 text-sm text-danger">
          {error}
        </p>
      )}
      {state ? (
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {SECTIONS.map((section) => (
            <div key={section.key}>
              <h3 className="tracking-section-title">{section.title}</h3>
              {state[section.key].length > 0 ? (
                <ul className="mt-1 list-disc space-y-1 pl-5 text-[15px] text-ink">
                  {state[section.key].map((line, index) => (
                    <li key={`${index}-${line}`} className="break-words">
                      {line}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-sm text-ink-muted">{section.empty}</p>
              )}
            </div>
          ))}
        </div>
      ) : (
        !error && <p className="mt-3 text-sm text-ink-muted">Loading...</p>
      )}
      <p className="mt-3 text-xs text-ink-muted">
        {enabled
          ? "This text is added to every chat of this project (and no other)."
          : "Tracking is off, so this text is not added to chats."}
      </p>
    </section>
  );
}
