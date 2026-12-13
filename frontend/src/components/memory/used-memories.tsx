"use client";

// "Used 2 memories" under a reply. It opens a small panel with the memories the model was given,
// a link to the Memory page, and "Not relevant or wrong?" for each one, which opens that memory
// for editing (decisions A59). It works the same live (stream event) and after a reload.

import Link from "next/link";
import { useId, useState } from "react";

import { MemoryIcon } from "@/components/icons";
import type { UsedMemory } from "@/lib/memories";

export default function UsedMemories({ memories }: { memories: UsedMemory[] }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  if (memories.length === 0) return null;
  const label = `Used ${memories.length} ${memories.length === 1 ? "memory" : "memories"}`;

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
        className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-line-strong bg-raised px-3 text-sm text-ink-muted hover:bg-surface-hover hover:text-ink"
      >
        <MemoryIcon className="size-4" />
        {label}
      </button>
      {open && (
        <div id={panelId} className="mt-2 rounded-card border border-line bg-raised p-3 text-sm shadow-soft">
          <p className="text-ink-muted">The answer could use these things you told Synoras before:</p>
          <ul className="mt-2 space-y-2">
            {memories.map((memory) => (
              <li key={memory.memory_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <span className="min-w-0 text-ink">{memory.text}</span>
                <Link
                  href={`/memory?edit=${memory.memory_id}`}
                  className="inline-flex min-h-10 items-center text-ink-muted underline underline-offset-2 hover:text-ink"
                >
                  Not relevant or wrong?
                  <span className="sr-only">: edit &ldquo;{memory.text}&rdquo;</span>
                </Link>
              </li>
            ))}
          </ul>
          <Link
            href="/memory"
            className="mt-1 inline-flex min-h-10 items-center text-ink-muted underline underline-offset-2 hover:text-ink"
          >
            Open the Memory page
          </Link>
        </div>
      )}
    </div>
  );
}
