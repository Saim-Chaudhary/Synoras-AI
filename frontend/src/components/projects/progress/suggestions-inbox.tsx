"use client";

// The inbox of suggested updates: what the model found in the chats of this project, the words it
// found them in, and Accept, Edit, Reject (decisions A74). Nothing here is true until it is accepted.

import { useCallback, useId, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import {
  KIND_LABELS,
  acceptAllSuggestions,
  acceptSuggestion,
  listSuggestions,
  rejectSuggestion,
  type Suggestion,
} from "@/lib/tracking";
import { useLoad } from "@/lib/use-load";

const PAGE = 20;
const MAX_TEXT = 300;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export default function SuggestionsInbox({
  projectId,
  version,
  onChanged,
}: {
  projectId: number;
  version: number;
  onChanged: () => void; // something was decided: the state, the lists, the badge and the board must be read again
}) {
  const [items, setItems] = useState<Suggestion[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | "all" | null>(null);
  const [rowError, setRowError] = useState<{ id: number; message: string } | null>(null);
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const inputId = useId();

  const load = useCallback(async () => {
    void version;
    try {
      const page = await listSuggestions(projectId, 0, PAGE);
      setItems(page.items);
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
      const page = await listSuggestions(projectId, items.length, PAGE);
      setItems((list) => [...list, ...page.items]);
      setTotal(page.total);
    } catch (problem) {
      setError(errorText(problem));
    }
  }

  async function decide(suggestion: Suggestion, action: "accept" | "reject", text?: string) {
    setBusyId(suggestion.suggestion_id);
    setRowError(null);
    setNote(null);
    try {
      if (action === "accept") await acceptSuggestion(projectId, suggestion.suggestion_id, text);
      else await rejectSuggestion(projectId, suggestion.suggestion_id);
      setItems((list) => list.filter((s) => s.suggestion_id !== suggestion.suggestion_id));
      setTotal((n) => Math.max(0, n - 1));
      setEditing(null);
      onChanged();
    } catch (problem) {
      setRowError({ id: suggestion.suggestion_id, message: errorText(problem) });
    }
    setBusyId(null);
  }

  async function acceptAll() {
    setBusyId("all");
    setNote(null);
    try {
      const result = await acceptAllSuggestions(projectId);
      setNote(
        result.failed > 0
          ? `Accepted ${result.accepted}. ${result.failed} could not be accepted: they stay in the list.`
          : `Accepted ${result.accepted}.`,
      );
      onChanged();
      await load();
    } catch (problem) {
      setError(errorText(problem));
    }
    setBusyId(null);
  }

  return (
    <section aria-labelledby="suggestions-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="suggestions-title" className="flex items-center gap-2 text-base font-semibold text-ink">
          Suggested updates
          {total > 0 && (
            <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-live px-1.5 text-xs font-semibold text-live-ink">
              {total}
              <span className="sr-only"> waiting</span>
            </span>
          )}
        </h2>
        {total > 1 && (
          <button type="button" disabled={busyId !== null} onClick={() => void acceptAll()} className={buttonClass("secondary")}>
            {busyId === "all" ? "Accepting..." : "Accept all"}
          </button>
        )}
      </div>
      <p className="mt-1 text-sm text-ink-muted">
        Found in your chats of this project. The model can be wrong, so nothing counts until you accept it.
      </p>
      <div aria-live="polite">{note && <p className="mt-2 text-sm text-ink">{note}</p>}</div>
      {error && (
        <p role="alert" className="mt-2 rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}

      {status === "loading" && <p className="mt-3 text-sm text-ink-muted">Loading...</p>}
      {status === "ready" && items.length === 0 && (
        <p className="mt-3 rounded-card border border-line bg-surface px-4 py-3 text-sm text-ink-muted">
          Nothing is waiting. After a chat in this project has been quiet for a few minutes, updates may appear here. You can also press
          &ldquo;Check this chat for updates&rdquo; inside a chat.
        </p>
      )}
      {items.length > 0 && (
        <ul className="tracking-list mt-3">
          {items.map((suggestion) => {
            const isEditing = editing?.id === suggestion.suggestion_id;
            const busy = busyId === suggestion.suggestion_id || busyId === "all";
            return (
              <li key={suggestion.suggestion_id} className="tracking-row">
                <div className="min-w-full flex-1 sm:min-w-0">
                  <span className="tracking-chip">{KIND_LABELS[suggestion.kind]}</span>
                  {isEditing ? (
                    <div className="mt-1.5">
                      <label htmlFor={`${inputId}-${suggestion.suggestion_id}`} className="sr-only">
                        Edit the text before accepting
                      </label>
                      <input
                        id={`${inputId}-${suggestion.suggestion_id}`}
                        value={editing.text}
                        maxLength={MAX_TEXT}
                        autoFocus
                        onChange={(event) => setEditing({ id: suggestion.suggestion_id, text: event.target.value })}
                        onKeyDown={(event) => {
                          if (event.key === "Escape") setEditing(null);
                        }}
                        className="tracking-input"
                      />
                    </div>
                  ) : (
                    <p className="mt-1 break-words text-[15px] font-medium text-ink">{suggestion.payload}</p>
                  )}
                  <p className="tracking-quote">&ldquo;{suggestion.evidence}&rdquo;</p>
                  {rowError?.id === suggestion.suggestion_id && (
                    <p role="alert" className="mt-1 text-sm text-danger">
                      {rowError.message}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-1">
                  {isEditing ? (
                    <>
                      <button
                        type="button"
                        disabled={busy || editing.text.trim() === ""}
                        onClick={() => void decide(suggestion, "accept", editing.text.trim())}
                        className={buttonClass("primary")}
                      >
                        Accept this text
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
                      <button type="button" disabled={busy} onClick={() => void decide(suggestion, "accept")} className={buttonClass("primary")}>
                        Accept
                      </button>
                      {suggestion.kind !== "task_done" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => {
                            setRowError(null);
                            setEditing({ id: suggestion.suggestion_id, text: suggestion.payload });
                          }}
                          className={buttonClass("quiet")}
                        >
                          Edit
                        </button>
                      )}
                      <button type="button" disabled={busy} onClick={() => void decide(suggestion, "reject")} className={buttonClass("quiet")}>
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {items.length < total && (
        <button type="button" onClick={() => void more()} className={`${buttonClass("secondary")} mt-3`}>
          Show more ({total - items.length} more)
        </button>
      )}
    </section>
  );
}
