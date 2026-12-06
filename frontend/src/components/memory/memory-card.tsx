"use client";

// One memory: what it says, how fresh it is, where it came from, and what the person can do
// with it. Delete asks first (a small box where the button was); Edit opens the form in place.

import Link from "next/link";
import { useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { AlertIcon, CheckIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  confirmMemory,
  deleteMemory,
  freshnessText,
  percent,
  typeLabel,
  updateMemory,
  type Memory,
} from "@/lib/memories";

import MemoryForm from "./memory-form";

type Props = {
  memory: Memory;
  startEditing?: boolean; // opened with "Not relevant / wrong" in a chat
  onChanged: (memory: Memory, message: string) => void; // a newer copy of this memory, and what happened
  onDeleted: (memoryId: number, message: string) => void;
  onHistory: (memory: Memory) => void;
};

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export default function MemoryCard({ memory, startEditing = false, onChanged, onDeleted, onHistory }: Props) {
  const [mode, setMode] = useState<"view" | "edit" | "delete">(startEditing ? "edit" : "view");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const archived = memory.status === "archived";
  const needsCheck = memory.status === "needs_check";
  const fresh = percent(memory);

  // Runs one action; a problem is shown on the card in words.
  async function act(action: () => Promise<Memory | void>, done?: string) {
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      if (result) onChanged(result, done ?? "Saved.");
    } catch (problem) {
      setError(messageOf(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      id={`memory-${memory.memory_id}`}
      aria-label={memory.text}
      className={`rounded-card border bg-raised p-4 ${needsCheck ? "border-line-strong" : "border-line"}`}
    >
      {mode === "edit" ? (
        <MemoryForm
          idPrefix={`edit-${memory.memory_id}`}
          initial={{ text: memory.text, type: memory.type, category: memory.category }}
          submitLabel="Save changes"
          busyLabel="Saving..."
          onCancel={() => setMode("view")}
          onSubmit={async (values) => {
            const saved = await updateMemory(memory.memory_id, values);
            setMode("view");
            onChanged(saved, "Saved. Editing counts as confirming it, so it is fresh again.");
          }}
        />
      ) : (
        <>
          <p className="text-base text-ink">{memory.text}</p>

          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full border border-line-strong px-2 py-0.5 text-ink-muted">{typeLabel(memory.type)}</span>
            <span className="rounded-full border border-line-strong px-2 py-0.5 text-ink-muted">{memory.category}</span>
            {needsCheck && (
              <span className="inline-flex items-center gap-1 rounded-full bg-live-soft px-2 py-0.5 font-medium text-ink">
                <AlertIcon className="size-3.5" />
                Needs a check
              </span>
            )}
          </div>

          {!archived && (
            <div className="mt-3 max-w-sm">
              <div
                role="meter"
                aria-label="How fresh this memory is"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={fresh}
                aria-valuetext={`${fresh}% sure. ${freshnessText(memory)}`}
                className="h-1.5 overflow-hidden rounded-full bg-line"
              >
                <div className={`h-full rounded-full ${needsCheck ? "bg-ink-muted" : "bg-accent"}`} style={{ width: `${fresh}%` }} />
              </div>
              <p className="mt-1 text-xs text-ink-muted">
                {fresh}% sure · {freshnessText(memory)}
              </p>
            </div>
          )}
          {archived && <p className="mt-3 text-xs text-ink-muted">{freshnessText(memory)}</p>}

          <p className="mt-1 flex flex-wrap items-center gap-x-1 text-xs text-ink-muted">
            {memory.source_chat_id !== null ? (
              <Link
                href={`/chat/${memory.source_chat_id}`}
                className="inline-flex min-h-10 items-center underline underline-offset-2 hover:text-ink"
              >
                From a chat
              </Link>
            ) : (
              <span className="py-2">Added by you (or its chat was deleted)</span>
            )}
            <span>· Saved {formatDate(memory.created_at)}</span>
          </p>

          {mode === "delete" ? (
            <div className="mt-3">
              <ConfirmBox
                title="Delete this memory?"
                detail="It will be removed for good, together with its history."
                busy={busy}
                error={error}
                onCancel={() => {
                  setMode("view");
                  setError(null);
                }}
                onConfirm={() =>
                  void act(async () => {
                    await deleteMemory(memory.memory_id);
                    onDeleted(memory.memory_id, "Memory deleted.");
                  })
                }
              />
            </div>
          ) : (
            <div className="mt-3 flex flex-wrap gap-1">
              {!archived && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act(() => confirmMemory(memory.memory_id), "Thanks. Marked as still true.")}
                  className={buttonClass(needsCheck ? "primary" : "quiet", "!min-h-10 !px-3")}
                >
                  <CheckIcon className="size-4" />
                  Still true
                </button>
              )}
              <button type="button" disabled={busy} onClick={() => setMode("edit")} className={buttonClass("quiet", "!min-h-10 !px-3")}>
                Edit
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void act(
                    () => updateMemory(memory.memory_id, { status: archived ? "active" : "archived" }),
                    archived ? "Moved back to your active memories." : "Archived. It is no longer used or checked.",
                  )
                }
                className={buttonClass("quiet", "!min-h-10 !px-3")}
              >
                {archived ? "Make active" : "Archive"}
              </button>
              <button type="button" disabled={busy} onClick={() => onHistory(memory)} className={buttonClass("quiet", "!min-h-10 !px-3")}>
                History
              </button>
              <button type="button" disabled={busy} onClick={() => setMode("delete")} className={buttonClass("quiet", "!min-h-10 !px-3 !text-danger")}>
                Delete
              </button>
            </div>
          )}
        </>
      )}

      <div aria-live="polite">
        {error && mode !== "delete" && (
          <p role="alert" className="mt-2 flex items-start gap-1.5 text-sm text-danger">
            <AlertIcon className="mt-0.5 size-4 shrink-0" />
            {error}
          </p>
        )}
      </div>
    </article>
  );
}
