"use client";

// "What Synoras knows about you": one paragraph written from the active memories (decisions A70).
// The server only sends it while everything it was written from still exists; while a new one is
// being written the card says so and asks again every few seconds.

import { useCallback, useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { getSummaryText, refreshSummaryText, type SummaryText } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

const POLL_MS = 3000;
const MAX_POLLS = 30;

const NOTES: Record<Exclude<SummaryText["state"], "off" | "ready">, string> = {
  too_few: "Once Synoras has at least two memories about you, a short summary appears here.",
  unavailable: "No summary: the model that writes it is not set up.",
  updating: "Updating...",
  waiting: "The summary is not written yet. Press Refresh. It is written in the background, so the worker has to be running.",
};

// version changes after every action on the page; enabled is the memory switch.
export default function SummaryCard({ version, enabled }: { version: number; enabled: boolean }) {
  const [data, setData] = useState<{ summary: SummaryText; at: number } | null>(null);
  const [polls, setPolls] = useState(0);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    void version;
    void enabled;
    try {
      const summary = await getSummaryText();
      setData({ summary, at: Date.now() });
      setPolls(0);
      setNote(null);
    } catch {
      setData(null); // never keep showing an old paragraph that may contain something deleted
    }
  }, [version, enabled]);
  useLoad(load);

  const writing = data !== null && (data.summary.state === "updating" || data.summary.newer);
  const waitingForNew = data?.summary.state === "updating";
  useEffect(() => {
    if (!waitingForNew || polls >= MAX_POLLS) return;
    const timer = setTimeout(async () => {
      try {
        const summary = await getSummaryText();
        setData({ summary, at: Date.now() });
      } catch {
        // try again on the next tick
      }
      setPolls((n) => n + 1);
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [waitingForNew, polls]);

  async function refresh() {
    setBusy(true);
    setNote(null);
    try {
      const summary = await refreshSummaryText();
      setData({ summary, at: Date.now() });
      setPolls(0);
      if (summary.state === "ready" && !summary.newer) setNote("Already up to date: no memory has changed.");
      if (summary.newer) setTimeout(() => void load(), 8000);
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (!enabled || !data || data.summary.state === "off") return null;
  const { summary, at } = data;

  return (
    <section aria-labelledby="memory-summary-title" className="memory-summary">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="memory-summary-title" className="text-base font-semibold text-ink">
          What Synoras knows about you
        </h2>
        {summary.state !== "too_few" && summary.state !== "unavailable" && (
          <button type="button" disabled={busy} onClick={() => void refresh()} className={buttonClass("secondary")}>
            {busy ? "Refreshing..." : "Refresh"}
          </button>
        )}
      </div>
      <div aria-live="polite">
        {summary.state === "ready" ? (
          <>
            <p className="mt-2 text-ink">{summary.text}</p>
            <p className="mt-2 text-xs text-ink-muted">
              {summary.generated_at && `Updated ${timeAgo(summary.generated_at, at)}, `}from {summary.memory_count} memories
              {writing && " · New changes will be added shortly"}
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-ink-muted">{NOTES[summary.state as keyof typeof NOTES]}</p>
        )}
        {note && <p className="mt-1 text-xs text-ink-muted">{note}</p>}
      </div>
    </section>
  );
}
