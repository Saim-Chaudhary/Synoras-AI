"use client";

// The list on the left: All documents, Unsorted, and your collections (create, rename, delete).
// On a narrow screen it becomes a drop-down.

import { useState, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import type { CollectionList } from "@/lib/collections";

export type Scope = "all" | "unsorted" | number;

type Props = {
  list: CollectionList;
  scope: Scope;
  onScope: (scope: Scope) => void;
  onCreate: (name: string) => Promise<string | null>; // returns an error message, or null
  onRename: (collectionId: number, name: string) => Promise<string | null>;
  onDelete: (collectionId: number, documents: "keep" | "delete") => Promise<string | null>;
};

const FIELD =
  "min-h-10 min-w-0 flex-1 rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40";

export default function CollectionsPanel({ list, scope, onScope, onCreate, onRename, onDelete }: Props) {
  const [mode, setMode] = useState<"view" | "create" | "rename" | "delete">("view");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const current = list.collections.find((c) => c.collection_id === scope);

  const items: { scope: Scope; label: string; count: number }[] = [
    { scope: "all", label: "All documents", count: list.total_documents },
    { scope: "unsorted", label: "Unsorted", count: list.unsorted.document_count },
    ...list.collections.map((c) => ({ scope: c.collection_id as Scope, label: c.name, count: c.document_count })),
  ];

  function open(next: typeof mode, value = "") {
    setMode(next);
    setName(value);
    setError(null);
  }

  async function run(action: Promise<string | null>) {
    setBusy(true);
    const problem = await action;
    setBusy(false);
    if (problem) setError(problem);
    else open("view");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    void run(mode === "create" ? onCreate(name.trim()) : onRename(current!.collection_id, name.trim()));
  }

  return (
    <nav aria-label="Collections" className="text-sm">
      <label className="block text-ink-muted md:hidden">
        Collection
        <select
          value={String(scope)}
          onChange={(event) => {
            const value = event.target.value;
            onScope(value === "all" || value === "unsorted" ? value : Number(value));
          }}
          className="mt-1 block min-h-10 w-full rounded-control border border-line-strong bg-raised px-2 text-base text-ink"
        >
          {items.map((item) => (
            <option key={String(item.scope)} value={String(item.scope)}>
              {item.label} ({item.count})
            </option>
          ))}
        </select>
      </label>

      <ul className="hidden space-y-0.5 md:block">
        {items.map((item) => {
          const active = item.scope === scope;
          return (
            <li key={String(item.scope)} className={`relative rounded-control ${active ? "bg-live-soft" : "hover:bg-surface-hover"}`}>
              {active && <span aria-hidden="true" className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-live" />}
              <button
                type="button"
                aria-current={active ? "true" : undefined}
                onClick={() => {
                  open("view");
                  onScope(item.scope);
                }}
                title={item.label}
                className="flex min-h-10 w-full items-center justify-between gap-2 py-2 pl-3 pr-2 text-left text-ink"
              >
                <span className="truncate">{item.label}</span>
                <span className="shrink-0 text-ink-faint">{item.count}</span>
              </button>
            </li>
          );
        })}
      </ul>

      <div className="mt-3">
        {mode === "view" && (
          <div className="flex flex-wrap gap-1">
            <button type="button" onClick={() => open("create")} className={buttonClass("secondary")}>
              New collection
            </button>
            {current && (
              <>
                <button type="button" onClick={() => open("rename", current.name)} className={buttonClass("quiet", "!px-2")}>
                  Rename
                </button>
                <button type="button" onClick={() => open("delete")} className={buttonClass("quiet", "!px-2")}>
                  Delete
                </button>
              </>
            )}
          </div>
        )}

        {(mode === "create" || mode === "rename") && (
          <form onSubmit={submit} className="flex flex-wrap gap-2">
            <label htmlFor="collection-name" className="sr-only">
              Collection name
            </label>
            <input
              id="collection-name"
              autoFocus
              maxLength={150}
              placeholder="Collection name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              onKeyDown={(event) => event.key === "Escape" && open("view")}
              className={FIELD}
            />
            <button type="submit" disabled={busy || !name.trim()} className={buttonClass("primary")}>
              Save
            </button>
            <button type="button" onClick={() => open("view")} className={buttonClass("secondary")}>
              Cancel
            </button>
          </form>
        )}

        {mode === "delete" && current && (
          <div role="alertdialog" aria-label={`Delete ${current.name}?`} className="rounded-card border border-danger-line bg-danger-soft p-3">
            <p className="break-words font-medium text-danger">Delete the collection “{current.name}”?</p>
            <p className="mt-1 text-ink-muted">What should happen to its {current.document_count} documents?</p>
            <div className="mt-2 flex flex-col gap-2">
              <button
                type="button"
                autoFocus
                disabled={busy}
                onClick={() => void run(onDelete(current.collection_id, "keep"))}
                className={buttonClass("secondary")}
              >
                Keep them in Unsorted
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(onDelete(current.collection_id, "delete"))}
                className={buttonClass("danger")}
              >
                Delete them too
              </button>
              <button type="button" onClick={() => open("view")} className={buttonClass("quiet")}>
                Cancel
              </button>
            </div>
          </div>
        )}
        {error && (
          <p role="alert" className="mt-2 text-danger">
            {error}
          </p>
        )}
      </div>
    </nav>
  );
}
