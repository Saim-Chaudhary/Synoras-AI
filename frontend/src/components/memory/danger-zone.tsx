"use client";

// The one button that removes everything. It needs the word DELETE typed first, and says how
// many memories were removed (decisions A58).

import { useState } from "react";

import { buttonClass } from "@/components/button";
import TextField from "@/components/text-field";
import { ApiError } from "@/lib/api";
import { deleteAllMemories } from "@/lib/memories";

const WORD = "DELETE";

export default function DangerZone({ total, onDeleted }: { total: number; onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (typed !== WORD) return;
    setBusy(true);
    setError(null);
    try {
      const { deleted } = await deleteAllMemories();
      setResult(`Deleted ${deleted} ${deleted === 1 ? "memory" : "memories"}.`);
      setOpen(false);
      setTyped("");
      onDeleted();
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="danger-title" className="mt-12 rounded-card border border-danger-line p-4">
      <h2 id="danger-title" className="text-base font-semibold text-danger">
        Danger zone
      </h2>
      <p className="mt-1 text-sm text-ink-muted">
        Delete all memories removes everything Synoras remembers about you, with all histories. This cannot be undone.
      </p>
      {result && (
        <p role="status" className="mt-3 text-sm text-success">
          {result}
        </p>
      )}
      {!open ? (
        <button
          type="button"
          disabled={total === 0}
          onClick={() => {
            setOpen(true);
            setResult(null);
          }}
          className={buttonClass("secondary", "mt-3 !border-danger-line !text-danger")}
        >
          Delete all memories
        </button>
      ) : (
        <form onSubmit={(event) => void submit(event)} className="mt-3" onKeyDown={(event) => event.key === "Escape" && setOpen(false)}>
          <TextField
            id="delete-all-confirm"
            label={`Type ${WORD} to confirm`}
            value={typed}
            onChange={setTyped}
            hint={`This will delete ${total} ${total === 1 ? "memory" : "memories"}.`}
            className="mt-0 max-w-xs"
          />
          {error && (
            <p role="alert" className="mt-2 text-sm text-danger">
              {error}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="submit" disabled={typed !== WORD || busy} className={buttonClass("danger")}>
              {busy ? "Deleting..." : "Delete all memories"}
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                setTyped("");
                setError(null);
              }}
              className={buttonClass("secondary")}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
