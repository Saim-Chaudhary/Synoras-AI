"use client";

// A quiet line above the message box after a reply: a memory was saved (with Undo), or something
// did not match what was remembered (with a link to review it). It never blocks anything and
// is read out politely by screen readers (decisions A59).

import Link from "next/link";
import { useState } from "react";

import { useChat } from "@/components/chat/chat-provider";
import { AlertIcon, CheckIcon, CloseIcon } from "@/components/icons";

export default function MemoryNotice() {
  const { memoryNotice, dismissMemoryNotice, undoSavedMemory } = useChat();
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!memoryNotice) return null;
  const { saved, conflicts, removed } = memoryNotice;
  if (saved.length === 0 && conflicts === 0 && removed === 0) return null;

  async function undo(memoryId: number) {
    setBusyId(memoryId);
    setError(null);
    const problem = await undoSavedMemory(memoryId);
    if (problem) setError(problem);
    setBusyId(null);
  }

  return (
    <div
      aria-live="polite"
      className="mb-3 flex items-start gap-2 rounded-card border border-line bg-raised px-3 py-2 text-sm text-ink shadow-soft"
    >
      <div className="min-w-0 flex-1 space-y-1">
        {saved.map((memory) => (
          <p key={memory.memory_id} className="flex flex-wrap items-center gap-x-2">
            <CheckIcon className="size-4 shrink-0 text-accent" />
            <span>
              Saved to memory: <span className="font-medium">{memory.text}</span>
            </span>
            <button
              type="button"
              disabled={busyId === memory.memory_id}
              onClick={() => void undo(memory.memory_id)}
              className="inline-flex min-h-10 items-center px-1 text-ink-muted underline underline-offset-2 hover:text-ink"
            >
              Undo
            </button>
          </p>
        ))}
        {removed > 0 && (
          <p className="py-2 text-ink-muted">
            {removed === 1 ? "Removed from memory." : `Removed ${removed} memories.`}
          </p>
        )}
        {conflicts > 0 && (
          <p className="flex flex-wrap items-center gap-x-2">
            <AlertIcon className="size-4 shrink-0" />
            <span>I noticed something that does not match what I remembered.</span>
            <Link href="/memory?tab=conflicts" className="inline-flex min-h-10 items-center px-1 underline underline-offset-2">
              Review it
            </Link>
          </p>
        )}
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={dismissMemoryNotice}
        aria-label="Dismiss this note"
        className="inline-flex size-10 shrink-0 items-center justify-center rounded-control text-ink-muted hover:bg-surface-hover hover:text-ink"
      >
        <CloseIcon className="size-4" />
      </button>
    </div>
  );
}
