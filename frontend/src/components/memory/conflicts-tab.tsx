"use client";

// Things you said that do not match what Synoras remembered. Nothing is changed until you pick
// one (keep old, use new, keep both) and press Save. After that the card says what was done.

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
  onLater: () => void; // "Decide later": nothing is changed
};

const CHOICES: { value: Resolution; label: string; explanation: string }[] = [
  { value: "keep_old", label: "Keep old", explanation: "Keep what I knew. Ignore the new statement." },
  { value: "use_new", label: "Use new", explanation: "Replace the old memory with the new one. The old text stays in its history." },
  { value: "keep_both", label: "Keep both", explanation: "Save both as separate memories." },
];

export default function ConflictsTab({ conflicts, empty, onResolved, onLater }: Props) {
  // The ones answered in this visit stay on screen with a short confirmation, even after the list
  // is loaded again without them.
  const [done, setDone] = useState(new Map<number, { conflict: MemoryConflict; resolution: Resolution }>());
  const [busy, setBusy] = useState<{ id: number; choice: Resolution } | null>(null);
  const [errors, setErrors] = useState(new Map<number, string>());
  const [picked, setPicked] = useState(new Map<number, Resolution>()); // nothing is preselected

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
          <li key={conflict.conflict_id} className="rounded-card border border-line bg-raised p-4 shadow-soft">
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
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  const choice = picked.get(conflict.conflict_id);
                  if (choice) void choose(conflict, choice);
                }}
              >
                <fieldset className="mt-4">
                  <legend className="text-sm font-semibold text-ink">Which one is right?</legend>
                  <div className="mt-2 space-y-2">
                    {CHOICES.map((choice) => (
                      <label
                        key={choice.value}
                        className="flex min-h-10 cursor-pointer items-center gap-3 rounded-control border border-line px-3 py-2 has-[:checked]:border-accent has-[:checked]:bg-accent-soft"
                      >
                        <input
                          type="radio"
                          name={`conflict-${conflict.conflict_id}`}
                          value={choice.value}
                          checked={picked.get(conflict.conflict_id) === choice.value}
                          onChange={() => setPicked((old) => new Map(old).set(conflict.conflict_id, choice.value))}
                          className="size-4 shrink-0"
                        />
                        <span className="min-w-0">
                          <span className="block text-sm font-semibold text-ink">{choice.label}</span>
                          <span className="block text-xs text-ink-muted">{choice.explanation}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                </fieldset>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="submit" disabled={busy !== null || !picked.has(conflict.conflict_id)} className={buttonClass("primary")}>
                    {busy?.id === conflict.conflict_id ? "Saving..." : "Save my choice"}
                  </button>
                  <button type="button" onClick={onLater} className={buttonClass("secondary")}>
                    Decide later
                  </button>
                </div>
              </form>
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
