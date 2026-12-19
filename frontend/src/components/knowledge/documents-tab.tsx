"use client";

// The Documents tab: drop zone, limit, search and sort, the list, and actions on several at once.

import { useRef, useState, type ChangeEvent, type DragEvent } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { UploadIcon } from "@/components/icons";
import type { CollectionSummary } from "@/lib/collections";
import type { KnowledgeDocument } from "@/lib/documents";
import type { Health } from "@/lib/graph";

import DocumentRow, { chipStatus, type RowActions } from "./document-row";

type Props = {
  documents: KnowledgeDocument[]; // of the chosen collection
  health: Map<number, Health>;
  collections: CollectionSummary[];
  meter: { used: number; max: number; label: string };
  maxUploadMb: number;
  uploading: string[]; // names of the files being sent right now
  onFiles: (files: File[]) => void;
  actions: RowActions;
};

const SORTS = {
  newest: (a: KnowledgeDocument, b: KnowledgeDocument) => b.document_id - a.document_id,
  name: (a: KnowledgeDocument, b: KnowledgeDocument) => a.file_name.localeCompare(b.file_name),
  status: (a: KnowledgeDocument, b: KnowledgeDocument) => chipStatus(a).localeCompare(chipStatus(b)),
};

export default function DocumentsTab({
  documents,
  health,
  collections,
  meter,
  maxUploadMb,
  uploading,
  onFiles,
  actions,
}: Props) {
  const picker = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<keyof typeof SORTS>("newest");
  const [chosen, setChosen] = useState<number[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const shown = documents
    .filter((d) => d.file_name.toLowerCase().includes(filter.trim().toLowerCase()))
    .sort(SORTS[sort]);
  // only what is visible can be acted on, so a hidden document is never deleted by accident
  const selected = chosen.filter((id) => shown.some((d) => d.document_id === id));
  const all = shown.length > 0 && selected.length === shown.length;

  function picked(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length) onFiles(files);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const files = Array.from(event.dataTransfer.files);
    if (files.length) onFiles(files);
  }

  async function run(action: Promise<string | null>) {
    setBusy(true);
    const problem = await action;
    setBusy(false);
    setError(problem);
    setConfirming(false);
    if (!problem) setChosen([]);
  }

  return (
    <div>
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        data-testid="drop-zone"
        className={`flex flex-wrap items-center gap-4 rounded-card border border-dashed p-4 ${over ? "border-accent bg-accent-soft" : "border-line-strong"}`}
      >
        <input ref={picker} type="file" multiple accept=".pdf,.txt,.md" onChange={picked} className="sr-only" tabIndex={-1} aria-label="Choose files to upload" />
        <UploadIcon className="size-6 shrink-0 text-accent" />
        <div className="min-w-0 flex-1 basis-60">
          <p className="font-semibold text-ink">Drop files here to add them</p>
          <p className="text-[13px] text-ink-muted">
            PDF, TXT or Markdown, up to {maxUploadMb} MB each. Building the graph sends the text to the extraction model (by
            default a cloud service).
          </p>
        </div>
        <button type="button" onClick={() => picker.current?.click()} className={buttonClass("primary")}>
          Upload files
        </button>
      </div>

      <div className="mt-3 flex items-center justify-end gap-3 text-[13px] text-ink-muted">
        <p data-testid="limit-meter">
          {meter.label}: {meter.used} of {meter.max}
        </p>
        <progress value={meter.used} max={meter.max} aria-label={meter.label} className="h-1.5 w-24 shrink-0" />
      </div>

      <ul aria-live="polite" className="mt-2 text-sm text-ink-muted">
        {uploading.map((name) => (
          <li key={name} className="break-words">
            Uploading {name}...
          </li>
        ))}
      </ul>

      {documents.length === 0 ? (
        <p className="mt-4 border-y border-line py-10 text-center text-ink-muted">
          No documents here yet.
        </p>
      ) : (
        <>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <input
              type="search"
              aria-label="Filter documents by name"
              placeholder="Filter by name"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              className="min-h-10 min-w-0 flex-1 rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
            />
            <label className="inline-flex items-center gap-1 text-sm text-ink-muted">
              Sort
              <select
                value={sort}
                onChange={(event) => setSort(event.target.value as keyof typeof SORTS)}
                className="min-h-10 rounded-control border border-line-strong bg-raised px-2 text-sm text-ink"
              >
                <option value="newest">Newest</option>
                <option value="name">Name</option>
                <option value="status">Status</option>
              </select>
            </label>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-ink-muted">
            <label className="inline-flex min-h-10 items-center gap-2">
              <input
                type="checkbox"
                checked={all}
                onChange={(event) => setChosen(event.target.checked ? shown.map((d) => d.document_id) : [])}
                className="size-4 accent-accent"
              />
              Select all
            </label>
            {selected.length > 0 && (
              <>
                <span>{selected.length} selected</span>
                <select
                  aria-label="Move selected documents to a collection"
                  value="pick"
                  disabled={busy}
                  onChange={(event) =>
                    void run(actions.move(selected, event.target.value === "unsorted" ? null : Number(event.target.value)))
                  }
                  className="min-h-10 rounded-control border border-line-strong bg-raised px-2 text-sm text-ink"
                >
                  <option value="pick" disabled>
                    Move to...
                  </option>
                  <option value="unsorted">Unsorted</option>
                  {collections.map((c) => (
                    <option key={c.collection_id} value={c.collection_id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <button type="button" onClick={() => setConfirming(true)} className={buttonClass("quiet")}>
                  Delete selected
                </button>
              </>
            )}
          </div>
          {confirming && (
            <div className="mt-2">
              <ConfirmBox
                title={`Delete ${selected.length} documents?`}
                detail="The files and everything only they support in the graph are removed."
                busy={busy}
                onConfirm={() => void run(actions.remove(selected))}
                onCancel={() => setConfirming(false)}
              />
            </div>
          )}
          {error && (
            <p role="alert" className="mt-2 text-sm text-danger">
              {error}
            </p>
          )}

          <h2 className="sr-only">Your documents</h2>
          <ul className="mt-2 divide-y divide-line border-y border-line empty:hidden">
            {shown.map((document) => (
              <DocumentRow
                key={document.document_id}
                document={document}
                health={health.get(document.document_id)}
                collections={collections}
                selected={chosen.includes(document.document_id)}
                onSelect={(on) =>
                  setChosen((list) => (on ? [...list, document.document_id] : list.filter((id) => id !== document.document_id)))
                }
                actions={actions}
              />
            ))}
          </ul>
          {shown.length === 0 && <p className="mt-3 text-sm text-ink-muted">No document name matches.</p>}
        </>
      )}
    </div>
  );
}
