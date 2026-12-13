"use client";

// One document in the list: select box, name, status, progress, why it failed, and its actions.

import { useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { AlertIcon, CheckIcon } from "@/components/icons";
import type { CollectionSummary } from "@/lib/collections";
import type { KnowledgeDocument } from "@/lib/documents";
import { formatDate } from "@/lib/format";
import type { Health } from "@/lib/graph";

export type RowActions = {
  useInChat: (document: KnowledgeDocument) => void;
  move: (documentIds: number[], collectionId: number | null) => Promise<string | null>;
  reindex: (documentId: number) => Promise<string | null>;
  retryGraph: (documentId: number) => Promise<string | null>;
  rebuild: (documentId: number) => Promise<string | null>;
  remove: (documentIds: number[]) => Promise<string | null>;
  viewGraph: (documentId: number) => void;
};

export type ChipStatus = "Indexing" | "Building graph" | "Ready" | "Failed" | "No graph";

export function chipStatus(document: KnowledgeDocument): ChipStatus {
  const { status, graph_status } = document;
  if (status === "Processing") return "Indexing";
  if (status === "Failed" || graph_status === "Failed") return "Failed";
  if (graph_status === "Extracting" || graph_status === "Pending") return "Building graph";
  return graph_status === "Ready" ? "Ready" : "No graph";
}

const CHIP: Record<ChipStatus, string> = {
  Indexing: "bg-surface-hover text-ink-muted",
  "Building graph": "bg-surface-hover text-ink-muted",
  "No graph": "bg-surface-hover text-ink-muted",
  Ready: "bg-accent-soft text-accent",
  Failed: "bg-danger-soft text-danger",
};

type Props = {
  document: KnowledgeDocument;
  health: Health | undefined;
  collections: CollectionSummary[];
  selected: boolean;
  onSelect: (selected: boolean) => void;
  actions: RowActions;
};

export default function DocumentRow({ document, health, collections, selected, onSelect, actions }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { document_id, file_name, status, graph_status, chunk_count } = document;
  const chip = chipStatus(document);
  const done = status === "Processing" ? document.embedded_count : document.extracted_count;

  async function run(action: Promise<string | null>) {
    setBusy(true);
    setError(await action);
    setBusy(false);
  }

  return (
    <li className={`p-4 ${selected ? "bg-accent-soft" : "bg-raised"}`} data-testid="document-row">
      <div className="flex items-start gap-1">
        <label className="-ml-3 -mt-2 flex size-10 shrink-0 cursor-pointer items-center justify-center">
          <input
            type="checkbox"
            aria-label={`Select ${file_name}`}
            checked={selected}
            onChange={(event) => onSelect(event.target.checked)}
            className="size-4"
          />
        </label>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h3 className="min-w-0 flex-1 truncate font-semibold text-ink" title={file_name}>
              {file_name}
            </h3>
            <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${CHIP[chip]}`}>
              {chip === "Ready" && <CheckIcon className="size-3.5" />}
              {chip === "Failed" && <AlertIcon className="size-3.5" />}
              {chip}
            </span>
          </div>
          <p className="mt-1 text-sm text-ink-faint">
            {document.file_type} · {formatDate(document.created_at)}
            {status === "Indexed" && ` · ${chunk_count} ${chunk_count === 1 ? "piece" : "pieces"}`}
          </p>
          {health && health.entities > 0 && (
            <button
              type="button"
              onClick={() => actions.viewGraph(document_id)}
              className="mt-1 min-h-10 rounded-full border border-line px-3 text-xs text-ink-muted hover:bg-surface-hover"
              data-testid="health-badge"
            >
              {health.entities} entities · {health.relations} relations
              {health.unconnected > 0 && ` · ${health.unconnected} unconnected`} · view graph
            </button>
          )}
        </div>
      </div>

      {(chip === "Indexing" || chip === "Building graph") && (
        <div className="mt-2 text-sm text-ink-muted">
          {chunk_count > 0 && (
            <progress value={done} max={chunk_count} aria-label={`Progress of ${file_name}`} className="h-1.5 w-full" />
          )}
          <p>
            {chip === "Indexing"
              ? chunk_count > 0
                ? `Indexing: ${done} of ${chunk_count} pieces`
                : "Waiting to be indexed. If this stays, check that the worker is running."
              : `${document.rebuilding ? "Rebuilding (the old graph stays in use)" : "Building the graph"}: ${done} of ${chunk_count} pieces`}
          </p>
        </div>
      )}
      {status === "Failed" && document.failure_reason && <p className="mt-2 text-sm text-danger">{document.failure_reason}</p>}
      {document.graph_error && (
        <p className={`mt-2 text-sm ${graph_status === "Failed" ? "text-danger" : "text-ink-muted"}`}>{document.graph_error}</p>
      )}
      {error && !confirming && (
        <p role="alert" className="mt-2 text-sm text-danger">
          {error}
        </p>
      )}

      {confirming ? (
        <div className="mt-3">
          <ConfirmBox
            title="Delete this document?"
            detail="The file and everything only it supports in the graph are removed."
            busy={busy}
            error={error}
            onConfirm={() => void run(actions.remove([document_id]))}
            onCancel={() => setConfirming(false)}
          />
        </div>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-1">
          {status === "Indexed" && (
            <button type="button" onClick={() => actions.useInChat(document)} className={buttonClass("quiet", "!px-2")}>
              Use in chat
            </button>
          )}
          {status === "Failed" && (
            <button type="button" disabled={busy} onClick={() => void run(actions.reindex(document_id))} className={buttonClass("quiet", "!px-2")}>
              Retry
            </button>
          )}
          {status === "Indexed" && (graph_status === "Failed" || graph_status === null) && (
            <button type="button" disabled={busy} onClick={() => void run(actions.retryGraph(document_id))} className={buttonClass("quiet", "!px-2")}>
              {graph_status === null ? "Build graph" : "Retry graph"}
            </button>
          )}
          {graph_status === "Ready" && (
            <button type="button" disabled={busy} onClick={() => void run(actions.rebuild(document_id))} className={buttonClass("quiet", "!px-2")}>
              Rebuild graph
            </button>
          )}
          <label className="inline-flex items-center gap-1 px-2 text-sm text-ink-muted">
            <span>Move to</span>
            <select
              aria-label={`Move ${file_name} to a collection`}
              value={document.collection_id ?? ""}
              disabled={busy}
              onChange={(event) =>
                void run(actions.move([document_id], event.target.value ? Number(event.target.value) : null))
              }
              className="min-h-10 max-w-[10rem] rounded-control border border-line-strong bg-raised px-2 text-sm text-ink"
            >
              <option value="">Unsorted</option>
              {collections.map((c) => (
                <option key={c.collection_id} value={c.collection_id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => {
              setError(null);
              setConfirming(true);
            }}
            className={buttonClass("quiet", "!px-2")}
          >
            Delete
          </button>
        </div>
      )}
    </li>
  );
}
