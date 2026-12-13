"use client";

// The history of one memory in a modal window: every version with its date and reason, and a
// Restore button. It uses the browser's own <dialog>, which keeps the keyboard focus inside,
// closes with Escape, and hides the page behind it from screen readers.

import { useCallback, useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import { CloseIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { memoryVersions, REASON_TEXT, restoreMemory, typeLabel, type Memory, type MemoryVersion } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

type Props = {
  memory: Memory;
  onRestored: (memory: Memory) => void;
  onClose: () => void;
};

export default function HistoryDialog({ memory, onRestored, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [versions, setVersions] = useState<MemoryVersion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [current, setCurrent] = useState(memory);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    const box = dialog.current;
    if (box && !box.open) box.showModal();
  }, []);

  const load = useCallback(async () => {
    try {
      setVersions(await memoryVersions(memory.memory_id));
      setError(null);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
  }, [memory.memory_id]);
  useLoad(load);

  async function restore(version: MemoryVersion) {
    setBusyId(version.version_id);
    setNote(null);
    try {
      const restored = await restoreMemory(memory.memory_id, version.version_id);
      setCurrent(restored);
      onRestored(restored);
      setNote("Restored. This version is now the memory, and it counts as confirmed.");
      await load();
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="history-title"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current?.close()}
      className="m-auto max-h-[85vh] w-[min(36rem,calc(100vw-2rem))] rounded-card border border-line bg-canvas p-0 text-ink shadow-soft backdrop:bg-canvas/75"
    >
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <h2 id="history-title" className="text-lg font-semibold text-ink">
            History
          </h2>
          <p className="mt-0.5 truncate text-sm text-ink-muted">{current.text}</p>
        </div>
        <button
          type="button"
          onClick={() => dialog.current?.close()}
          aria-label="Close history"
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-control text-ink-muted hover:bg-surface-hover hover:text-ink"
        >
          <CloseIcon className="size-5" />
        </button>
      </div>

      <div className="max-h-[60vh] overflow-y-auto px-5 py-4">
        {error && (
          <div role="alert" className="mb-3 rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
            {error}{" "}
            <button type="button" onClick={() => void load()} className="underline">
              Try again
            </button>
          </div>
        )}
        {note && (
          <p role="status" className="mb-3 text-sm text-success">
            {note}
          </p>
        )}
        {!versions && !error && (
          <p role="status" className="text-ink-muted">
            Loading history...
          </p>
        )}
        {versions && (
          <ol className="space-y-3">
            {versions.map((version, index) => {
              const same = version.text === current.text && version.type === current.type;
              return (
                <li key={version.version_id} className="rounded-control border border-line bg-raised p-3">
                  <p className="text-sm text-ink">{version.text}</p>
                  <p className="mt-1 text-xs text-ink-muted">
                    {REASON_TEXT[version.reason]} · {formatDateTime(version.changed_at)} · {typeLabel(version.type)}
                    {index === 0 && <span className="ml-2 font-medium text-ink">Current</span>}
                  </p>
                  {!same && (
                    <button
                      type="button"
                      disabled={busyId !== null}
                      onClick={() => void restore(version)}
                      className={buttonClass("secondary", "mt-2 !min-h-10 !px-3")}
                    >
                      {busyId === version.version_id ? "Restoring..." : "Restore this version"}
                    </button>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </dialog>
  );
}
