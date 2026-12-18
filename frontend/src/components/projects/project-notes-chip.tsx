"use client";

// "Using project notes" under a reply: the project state was added to the prompt (decisions A76).
// It opens a small panel with that state and a link to the Progress tab. It only shows for replies in
// a chat of that project, and the state is read when the panel opens.

import Link from "next/link";
import { useId, useState } from "react";

import { BookIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { getState, type ProjectState } from "@/lib/tracking";

const SECTIONS: { key: "left" | "decisions" | "tech" | "built"; title: string }[] = [
  { key: "left", title: "Left to do" },
  { key: "decisions", title: "Key decisions" },
  { key: "tech", title: "Tech and how we built it" },
  { key: "built", title: "Built so far" },
];

export default function ProjectNotesChip({ projectId }: { projectId: number }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<ProjectState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const panelId = useId();

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next) return;
    try {
      setState(await getState(projectId)); // read again each time it opens: it may have changed
      setError(null);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    }
  }

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => void toggle()}
        className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-line-strong bg-raised px-3 text-sm text-ink-muted hover:bg-surface-hover hover:text-ink"
      >
        <BookIcon className="size-4" />
        Using project notes
      </button>
      {open && (
        <div id={panelId} className="mt-2 rounded-card border border-line bg-raised p-3 text-sm shadow-soft">
          <p className="text-ink-muted">The answer could use this state of the project (only items you accepted and the task board):</p>
          {error && (
            <p role="alert" className="mt-2 text-danger">
              {error}
            </p>
          )}
          {state &&
            SECTIONS.filter((section) => state[section.key].length > 0).map((section) => (
              <div key={section.key} className="mt-2">
                <h3 className="tracking-section-title">{section.title}</h3>
                <ul className="mt-0.5 list-disc space-y-0.5 pl-5 text-ink">
                  {state[section.key].map((line, index) => (
                    <li key={`${index}-${line}`} className="break-words">
                      {line}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          <Link href={`/projects/${projectId}/progress`} className="tracking-link mt-1">
            Open Progress
          </Link>
        </div>
      )}
    </div>
  );
}
