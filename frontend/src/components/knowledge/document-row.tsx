"use client";

// One document in the list: name, status, indexing progress, why it failed, re-index and delete.

import { useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import GraphSection from "@/components/knowledge/graph-section";
import type { KnowledgeDocument } from "@/lib/documents";
import { formatDate } from "@/lib/format";

const BADGE = {
  Processing: "border-line-strong text-ink-muted",
  Indexed: "border-accent text-accent",
  Failed: "border-danger-line bg-danger-soft text-danger",
};

type Props = {
  document: KnowledgeDocument;
  onReindex: (documentId: number) => Promise<string | null>; // returns an error message, or null
  onDelete: (documentId: number) => Promise<string | null>;
  onBuildGraph: (documentId: number) => Promise<string | null>;
};

export default function DocumentRow({ document, onReindex, onDelete, onBuildGraph }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { document_id, file_name, status, chunk_count, embedded_count } = document;

  async function run(action: (documentId: number) => Promise<string | null>) {
    setBusy(true);
    setError(await action(document_id));
    setBusy(false);
  }

  return (
    <li className="rounded-card border border-line bg-raised p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="min-w-0 flex-1 truncate font-medium text-ink" title={file_name}>
          {file_name}
        </h2>
        <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${BADGE[status]}`}>{status}</span>
      </div>
      <p className="mt-1 text-sm text-ink-faint">
        {document.file_type} · {formatDate(document.created_at)}
        {status === "Indexed" && ` · ${chunk_count} ${chunk_count === 1 ? "piece" : "pieces"}`}
      </p>

      {status === "Processing" && (
        <div className="mt-3">
          {chunk_count > 0 ? (
            <progress
              value={embedded_count}
              max={chunk_count}
              aria-label={`Indexing ${file_name}`}
              className="h-1.5 w-full accent-accent"
            />
          ) : null}
          <p className="text-sm text-ink-muted">
            {chunk_count > 0
              ? `Indexing: ${embedded_count} of ${chunk_count} pieces`
              : "Waiting to be indexed. If this stays, check that the worker is running."}
          </p>
        </div>
      )}

      {status === "Failed" && document.failure_reason && (
        <p className="mt-2 text-sm text-danger">{document.failure_reason}</p>
      )}
      {status === "Indexed" && <GraphSection document={document} busy={busy} onBuild={() => void run(onBuildGraph)} />}
      {error && !confirming && (
        <p role="alert" className="mt-2 text-sm text-danger">
          {error}
        </p>
      )}

      {confirming ? (
        <div className="mt-3">
          <ConfirmBox
            title="Delete this document?"
            detail="The file and everything indexed from it are removed."
            busy={busy}
            error={error}
            onConfirm={() => void run(onDelete)}
            onCancel={() => setConfirming(false)}
          />
        </div>
      ) : (
        <div className="mt-2 flex gap-2">
          <button type="button" disabled={busy} onClick={() => void run(onReindex)} className={buttonClass("quiet", "!px-2")}>
            Re-index
          </button>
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
