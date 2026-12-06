"use client";

// Things you said that do not match what Synoras remembered. Nothing is changed until you choose
// (keep old, use new, keep both). After a choice the card says what was done.

import { useState, type ReactNode } from "react";

import { buttonClass } from "@/components/button";
import { AlertIcon, CheckIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { RESOLUTION_TEXT, resolveConflict, type MemoryConflict, type Resolution } from "@/lib/memories";

type Props = {
  conflicts: MemoryConflict[];
  empty: ReactNode; // shown when nothing is left to decide
  onResolved: () => void; // the memories and the numbers changed: reload them
};

const CHOICES: { value: Resolution; label: string; explanation: string }[] = [
  { value: "keep_old", label: "Keep old", explanation: "Keep what I knew. Ignore the new statement." },
  { value: "use_new", label: "Use new", explanation: "Replace the old memory with the new one. The old text stays in its history." },
  { value: "keep_both", label: "Keep both", explanation: "Save both as separate memories." },
];

export default function ConflictsTab({ conflicts, empty, onResolved }: Props) {
  // The ones answered in this visit stay on screen with a short confirmation, even after the list
  // is loaded again without them.
  const [done, setDone] = useState(new Map<number, { conflict: MemoryConflict; resolution: Resolution }>());
  const [busy, setBusy] = useState<{ id: number; choice: Resolution } | null>(null);
  const [errors, setErrors] = useState(new Map<number, string>());

  async function choose(conflict: MemoryConflict, resolution: Resolution) {
    setBusy({ id: conflict.conflict_id, choice: resolution });
    setErrors((old) => new Map(old).set(conflict.conflict_id, ""));
    try {
      await resolveConflict(conflict.conflict_id, resolution);
      setDone((old) => new Map(old).set(conflict.conflict_id, { conflict, resolution }));
      onResolved();
    } catch (error) {
      const message =
        error instanceof ApiError && error.status === 409
          ? "This was already decided. Reload the page to see the latest."
          : error instanceof ApiError
            ? error.message
            : "Something went wrong. Please try again.";
      setErrors((old) => new Map(old).set(conflict.conflict_id, message));
    } finally {
      setBusy(null);
    }
  }

  const shown = [
    ...conflicts,
    ...[...done.values()].map((d) => d.conflict).filter((c) => !conflicts.some((x) => x.conflict_id === c.conflict_id)),
  ].sort((a, b) => b.conflict_id - a.conflict_id);
  if (shown.length === 0) return <>{empty}</>;

  return (
    <ul className="space-y-4">
      {shown.map((conflict) => {
        const result = done.get(conflict.conflict_id)?.resolution;
        const problem = errors.get(conflict.conflict_id);
        return (
          <li key={conflict.conflict_id} className="rounded-card border border-line-strong bg-raised p-4">
            <p className="flex items-center gap-1.5 text-xs text-ink-muted">
              <AlertIcon className="size-4" />
              Noticed on {formatDate(conflict.created_at)}
            </p>
            <dl className="mt-3 space-y-3">
              <div>
                <dt className="text-sm text-ink-muted">You told me before:</dt>
                <dd className="mt-0.5 text-base text-ink">{conflict.existing_text}</dd>
              </div>
              <div>
                <dt className="text-sm text-ink-muted">Now you said:</dt>
                <dd className="mt-0.5 text-base text-ink">{conflict.new_text}</dd>
              </div>
            </dl>

            {result ? (
              <p role="status" className="mt-4 flex items-start gap-1.5 text-sm text-success">
                <CheckIcon className="mt-0.5 size-4 shrink-0" />
                {RESOLUTION_TEXT[result]}
              </p>
            ) : (
              <>
                <p className="mt-4 text-sm font-medium text-ink">Which one is right?</p>
                <ul className="mt-2 grid gap-2 sm:grid-cols-3">
                  {CHOICES.map((choice) => (
                    <li key={choice.value} className="flex flex-col">
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void choose(conflict, choice.value)}
                        aria-describedby={`why-${conflict.conflict_id}-${choice.value}`}
                        className={buttonClass(choice.value === "use_new" ? "primary" : "secondary", "w-full")}
                      >
                        {busy?.id === conflict.conflict_id && busy.choice === choice.value ? "Saving..." : choice.label}
                      </button>
                      <span id={`why-${conflict.conflict_id}-${choice.value}`} className="mt-1 text-xs text-ink-muted">
                        {choice.explanation}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            {problem && (
              <p role="alert" className="mt-2 flex items-start gap-1.5 text-sm text-danger">
                <AlertIcon className="mt-0.5 size-4 shrink-0" />
                {problem}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
