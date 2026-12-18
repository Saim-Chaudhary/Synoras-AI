"use client";

// What was accepted: decisions and notes, and tools and solutions, as short rows with Edit and Delete
// (decisions A74). These rows, with the task board, are the only source of the project state.

import { useCallback, useId, useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { ApiError } from "@/lib/api";
import { deleteFact, listFacts, updateFact, type Fact } from "@/lib/tracking";
import { useLoad } from "@/lib/use-load";

const GROUPS: { title: string; kinds: Fact["kind"][]; empty: string }[] = [
  { title: "Decisions and notes", kinds: ["decision", "note"], empty: "No decision accepted yet." },
  { title: "Tech and how we built it", kinds: ["tech", "solution"], empty: "No tool or solution accepted yet." },
];
const KIND_NAMES: Record<Fact["kind"], string> = { decision: "Decision", note: "Note", tech: "Tech", solution: "Solved" };
const MAX_TEXT = 300;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export default function FactsLists({ projectId, version, onChanged }: { projectId: number; version: number; onChanged: () => void }) {
  const [facts, setFacts] = useState<Fact[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);
  const inputId = useId();

  const load = useCallback(async () => {
    void version;
    try {
      const page = await listFacts(projectId, 0, 100);
      setFacts(page.items);
      setTotal(page.total);
      setStatus("ready");
    } catch (problem) {
      setStatus("error");
      setError(errorText(problem));
    }
  }, [projectId, version]);
  useLoad(load);

  async function more() {
    try {
      const page = await listFacts(projectId, facts.length, 100);
      setFacts((list) => [...list, ...page.items]);
      setTotal(page.total);
    } catch (problem) {
      setError(errorText(problem));
    }
  }

  async function save(fact: Fact, text: string) {
    setBusy(true);
    setRowError(null);
    try {
      const saved = await updateFact(projectId, fact.fact_id, text);
      setFacts((list) => list.map((f) => (f.fact_id === saved.fact_id ? saved : f)));
      setEditing(null);
      onChanged();
    } catch (problem) {
      setRowError(errorText(problem));
    }
    setBusy(false);
  }

  async function remove(fact: Fact) {
    setBusy(true);
    setRowError(null);
    try {
      await deleteFact(projectId, fact.fact_id);
      setFacts((list) => list.filter((f) => f.fact_id !== fact.fact_id));
      setTotal((n) => Math.max(0, n - 1));
      setDeleting(null);
      onChanged();
    } catch (problem) {
      setRowError(errorText(problem));
    }
    setBusy(false);
  }

  if (status === "error") {
    return (
      <p role="alert" className="rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
        {error}
      </p>
    );
  }

  return (
    <div className="space-y-5">
      {GROUPS.map((group) => {
        const rows = facts.filter((f) => group.kinds.includes(f.kind));
        return (
          <section key={group.title} aria-label={group.title}>
            <h2 className="text-base font-semibold text-ink">{group.title}</h2>
            {status === "loading" ? (
              <p className="mt-2 text-sm text-ink-muted">Loading...</p>
            ) : rows.length === 0 ? (
              <p className="mt-2 text-sm text-ink-muted">{group.empty}</p>
            ) : (
              <ul className="tracking-list mt-2">
                {rows.map((fact) => (
                  <li key={fact.fact_id} className="tracking-row items-center">
                    {editing?.id === fact.fact_id ? (
                      <>
                        <div className="min-w-full flex-1 sm:min-w-0">
                          <label htmlFor={`${inputId}-${fact.fact_id}`} className="sr-only">
                            Edit this item
                          </label>
                          <input
                            id={`${inputId}-${fact.fact_id}`}
                            value={editing.text}
                            maxLength={MAX_TEXT}
                            autoFocus
                            onChange={(event) => setEditing({ id: fact.fact_id, text: event.target.value })}
                            onKeyDown={(event) => {
                              if (event.key === "Escape") setEditing(null);
                            }}
                            className="tracking-input"
                          />
                        </div>
                        <button
                          type="button"
                          disabled={busy || editing.text.trim() === ""}
                          onClick={() => void save(fact, editing.text.trim())}
                          className={buttonClass("primary")}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(null);
                            setRowError(null);
                          }}
                          className={buttonClass("quiet")}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <span className="tracking-chip">{KIND_NAMES[fact.kind]}</span>
                        <p className="tracking-row-text">
                          {fact.text}
                          {fact.edited && <span className="ml-2 text-xs text-ink-muted">edited</span>}
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            setRowError(null);
                            setEditing({ id: fact.fact_id, text: fact.text });
                          }}
                          className={buttonClass("quiet")}
                        >
                          Edit<span className="sr-only">: {fact.text}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setRowError(null);
                            setDeleting(fact.fact_id);
                          }}
                          className={buttonClass("quiet")}
                        >
                          Delete<span className="sr-only">: {fact.text}</span>
                        </button>
                      </>
                    )}
                    {deleting === fact.fact_id && (
                      <div className="w-full">
                        <ConfirmBox
                          title="Delete this item?"
                          detail="The project state will be written again without it."
                          busy={busy}
                          error={rowError}
                          onConfirm={() => void remove(fact)}
                          onCancel={() => setDeleting(null)}
                        />
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
      {rowError && deleting === null && (
        <p role="alert" className="text-sm text-danger">
          {rowError}
        </p>
      )}
      {facts.length < total && (
        <button type="button" onClick={() => void more()} className={buttonClass("secondary")}>
          Show more ({total - facts.length} more)
        </button>
      )}
    </div>
  );
}
