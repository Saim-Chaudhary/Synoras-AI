"use client";

// One list of rows, loaded 25 at a time. The page asks again (version) after anything changes;
// the list then reloads as many as it was already showing, so the place is not lost.

import { useCallback, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import { listMemories, type Memory, type MemoryFilters, type MemorySort } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

import MemoryRow, { type RowActions } from "./memory-row";

export const PAGE = 25;

type Props = RowActions & {
  filters: MemoryFilters;
  sort: MemorySort;
  total: number; // how many there are under these filters
  version: number;
  hiddenId?: number | null; // shown somewhere else on the page
};

export default function MemoryList({ filters, sort, total, version, hiddenId, ...actions }: Props) {
  const [items, setItems] = useState<Memory[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const loaded = useRef(PAGE);
  const latest = useRef(0); // only the newest request may answer (typing in the search box)
  const { status, type, search, category } = filters;

  const load = useCallback(async () => {
    const mine = ++latest.current;
    void version;
    try {
      const found = await listMemories({ status, type, search, category, sort, limit: Math.min(loaded.current, 200) });
      if (mine !== latest.current) return;
      setItems(found);
      setError(null);
    } catch (problem) {
      if (mine === latest.current) setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
  }, [status, type, search, category, sort, version]);
  useLoad(load);

  async function showMore() {
    if (!items) return;
    const mine = ++latest.current;
    setBusy(true);
    try {
      const more = await listMemories({ status, type, search, category, sort, limit: PAGE, offset: items.length });
      if (mine !== latest.current) return;
      const known = new Set(items.map((m) => m.memory_id));
      const all = [...items, ...more.filter((m) => !known.has(m.memory_id))];
      loaded.current = Math.max(PAGE, all.length);
      setItems(all);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (error) {
    return (
      <p role="alert" className="px-4 py-3 text-sm text-danger">
        {error}
      </p>
    );
  }
  if (!items) {
    return (
      <p role="status" className="px-4 py-3 text-sm text-ink-muted">
        Loading...
      </p>
    );
  }
  return (
    <>
      <ul className="memory-list">
        {items
          .filter((m) => m.memory_id !== hiddenId)
          .map((memory) => (
            <MemoryRow key={memory.memory_id} memory={memory} {...actions} />
          ))}
      </ul>
      {total > items.length && (
        <div className="py-2 text-center">
          <button type="button" disabled={busy} onClick={() => void showMore()} className={buttonClass("secondary")}>
            {busy ? "Loading..." : `Show more (${total - items.length} more)`}
          </button>
        </div>
      )}
    </>
  );
}
