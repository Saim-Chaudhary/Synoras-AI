"use client";

// The scope menu next to the message box, with a checklist for "Selected documents".

import { useCallback, useRef, useState } from "react";

import { listCollections, type CollectionSummary } from "@/lib/collections";
import { listDocuments, type KnowledgeDocument } from "@/lib/documents";
import { useDismiss } from "@/lib/use-dismiss";
import { useLoad } from "@/lib/use-load";

import type { Scope } from "./use-scope";

type Props = {
  scope: Scope;
  onScope: (scope: Scope) => void;
  refreshKey: number; // changes when an attached file was added
};

export default function ScopeMenu({ scope, onScope, refreshKey }: Props) {
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const chooser = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, box, chooser);

  const load = useCallback(async () => {
    void refreshKey;
    try {
      const [groups, list] = await Promise.all([listCollections(), listDocuments()]);
      setCollections(groups.collections);
      setDocuments(list);
    } catch {
      // the menu still offers Off and All; sending will report a real problem
    }
  }, [refreshKey]);
  useLoad(load);

  const value =
    scope.mode === "collection" ? `c${scope.collectionId}` : scope.mode === "documents" ? "documents" : scope.mode;
  const chosen = scope.mode === "documents" ? scope.documentIds : [];
  const missing = scope.mode === "collection" && documents !== null && !collections.some((c) => c.collection_id === scope.collectionId);

  function pick(next: string) {
    setOpen(next === "documents");
    if (next === "off" || next === "all") onScope({ mode: next });
    else if (next === "documents") onScope({ mode: "documents", documentIds: chosen });
    else onScope({ mode: "collection", collectionId: Number(next.slice(1)) });
  }

  function toggle(documentId: number) {
    const next = chosen.includes(documentId) ? chosen.filter((id) => id !== documentId) : [...chosen, documentId];
    onScope({ mode: "documents", documentIds: next });
  }

  return (
    <div ref={box} className="relative flex min-w-0 items-center gap-1">
      <select
        aria-label="Answer from"
        value={value}
        onFocus={() => void load()}
        onChange={(event) => pick(event.target.value)}
        className={`min-h-10 min-w-0 max-w-[12rem] rounded-full border px-3 text-sm font-medium ${
          scope.mode === "off" ? "border-line-strong bg-raised text-ink" : "border-accent bg-accent-soft text-ink"
        }`}
      >
        <option value="off">No documents</option>
        <option value="all">All documents</option>
        {collections.length > 0 && (
          <optgroup label="Collection">
            {collections.map((c) => (
              <option key={c.collection_id} value={`c${c.collection_id}`}>
                {c.name}
              </option>
            ))}
          </optgroup>
        )}
        {missing && <option value={value}>Deleted collection</option>}
        <option value="documents">Selected documents{chosen.length ? ` (${chosen.length})` : ""}</option>
      </select>

      {scope.mode === "documents" && (
        <button
          ref={chooser}
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="min-h-10 rounded-full px-3 text-sm text-ink-muted hover:bg-surface-hover"
        >
          Choose
        </button>
      )}

      {open && scope.mode === "documents" && (
        <div
          role="group"
          aria-label="Documents to answer from"
          className="absolute bottom-full left-0 z-20 mb-2 max-h-64 w-72 max-w-[80vw] overflow-y-auto rounded-card border border-line bg-raised p-1.5 shadow-soft"
        >
          {documents?.length === 0 && <p className="p-2 text-sm text-ink-muted">You have no documents yet.</p>}
          {documents?.map((d) => (
            <label key={d.document_id} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-control px-2 text-sm text-ink hover:bg-surface-hover">
              <input type="checkbox" checked={chosen.includes(d.document_id)} onChange={() => toggle(d.document_id)} className="size-4 shrink-0 accent-accent" />
              <span className="truncate">{d.file_name}</span>
            </label>
          ))}
          <button type="button" onClick={() => setOpen(false)} className="mt-1 min-h-10 w-full rounded-control text-sm text-ink-muted hover:bg-surface-hover">
            Done
          </button>
        </div>
      )}
    </div>
  );
}
