"use client";

// The Documents tab of a project (FR-14): upload, status, re-index and delete. Chats of the project
// answer from these documents. They are not part of the personal knowledge base.

import { useCallback, useEffect, useRef, useState, type ChangeEvent, type DragEvent } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { AlertIcon, CheckIcon, UploadIcon } from "@/components/icons";
import { EmptyState } from "@/components/page/page-frame";
import { useProject } from "@/components/projects/project-context";
import { ApiError } from "@/lib/api";
import { deleteDocument, listProjectDocuments, reindexDocument, uploadProjectDocument, type KnowledgeDocument } from "@/lib/documents";
import { formatDate } from "@/lib/format";
import { useLoad } from "@/lib/use-load";

const POLL_MS = 2500;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

function working(document: KnowledgeDocument): boolean {
  return document.status === "Processing" || document.graph_status === "Pending" || document.graph_status === "Extracting";
}

function DocumentItem({ document, onChanged }: { document: KnowledgeDocument; onChanged: () => Promise<void> }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { document_id, file_name, status } = document;
  const chip = status === "Indexed" ? "Ready" : status;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="py-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="min-w-0 flex-1 break-all font-semibold text-ink">{file_name}</h3>
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            chip === "Ready" ? "bg-accent-soft text-accent" : chip === "Failed" ? "bg-danger-soft text-danger" : "bg-surface-hover text-ink-muted"
          }`}
        >
          {chip === "Ready" && <CheckIcon className="size-3.5" />}
          {chip === "Failed" && <AlertIcon className="size-3.5" />}
          {chip}
        </span>
      </div>
      <p className="mt-1 text-sm text-ink-muted">
        {document.file_type} · {formatDate(document.created_at)}
        {document.status === "Indexed" && working(document) && " · building the knowledge graph"}
      </p>
      {status === "Processing" && (
        <p className="mt-1 text-sm text-ink-muted">
          {document.chunk_count > 0
            ? `Indexing: ${document.embedded_count} of ${document.chunk_count} pieces`
            : "Waiting to be indexed. If this stays, check that the worker is running."}
        </p>
      )}
      {status === "Failed" && document.failure_reason && <p className="mt-1 text-sm text-danger">{document.failure_reason}</p>}
      {document.graph_error && <p className="mt-1 text-sm text-ink-muted">{document.graph_error}</p>}
      {error && !confirming && (
        <p role="alert" className="mt-1 text-sm text-danger">
          {error}
        </p>
      )}
      {confirming ? (
        <div className="mt-3 max-w-xl">
          <ConfirmBox
            title={`Delete "${file_name}"?`}
            detail="The file and everything only it supports in the graph are removed."
            busy={busy}
            error={error}
            onConfirm={() => void run(() => deleteDocument(document_id))}
            onCancel={() => setConfirming(false)}
          />
        </div>
      ) : (
        <div className="-ml-2 mt-1 flex flex-wrap gap-1">
          {status !== "Processing" && (
            <button type="button" disabled={busy} onClick={() => void run(() => reindexDocument(document_id))} className={buttonClass("quiet", "!px-2")}>
              Re-index
            </button>
          )}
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

export default function ProjectDocumentsPage() {
  const { project } = useProject();
  const projectId = project.project_id;
  const picker = useRef<HTMLInputElement>(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<string[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [over, setOver] = useState(false);

  const load = useCallback(async () => {
    try {
      setDocuments(await listProjectDocuments(projectId));
      setLoadError(null);
    } catch (error) {
      setLoadError(errorText(error));
    }
  }, [projectId]);
  useLoad(load);

  const waiting = documents?.some(working) ?? false;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, load]);

  async function upload(files: File[]) {
    setProblems([]);
    for (const file of files) {
      setUploading((names) => [...names, file.name]);
      try {
        await uploadProjectDocument(projectId, file);
        await load();
      } catch (error) {
        setProblems((list) => [...list, `${file.name}: ${errorText(error)}`]);
      }
      setUploading((names) => names.filter((name) => name !== file.name));
    }
  }

  function picked(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length) void upload(files);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const files = Array.from(event.dataTransfer.files);
    if (files.length) void upload(files);
  }

  return (
    <div>
      <h2 className="text-lg font-semibold text-ink">Documents</h2>
      <p className="mt-1 text-sm text-ink-muted">Chats of this project answer from these files. They stay out of your other chats.</p>

      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`mt-4 flex flex-wrap items-center gap-4 rounded-card border border-dashed p-4 ${over ? "border-accent bg-accent-soft" : "border-line-strong"}`}
      >
        <input ref={picker} type="file" multiple accept=".pdf,.txt,.md" onChange={picked} className="sr-only" tabIndex={-1} aria-label="Choose files to upload" />
        <UploadIcon className="size-6 shrink-0 text-accent" />
        <div className="min-w-0 flex-1 basis-60">
          <p className="font-semibold text-ink">Drop files here to add them</p>
          <p className="text-[13px] text-ink-muted">
            PDF, TXT or Markdown, up to 20 MB each. Building the graph sends the text to the extraction model (by default a cloud
            service).
          </p>
        </div>
        <button type="button" onClick={() => picker.current?.click()} className={buttonClass("primary")}>
          Upload files
        </button>
      </div>

      <div aria-live="polite" className="mt-2 text-sm">
        {uploading.map((name) => (
          <p key={name} className="break-words text-ink-muted">
            Uploading {name}...
          </p>
        ))}
        {problems.map((problem) => (
          <p key={problem} className="break-words text-danger">
            {problem}
          </p>
        ))}
      </div>

      <div className="mt-4">
        {loadError && (
          <div role="alert" className="max-w-md rounded-card border border-danger-line bg-danger-soft p-4">
            <p className="text-danger">{loadError}</p>
            <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-3")}>
              Try again
            </button>
          </div>
        )}
        {!documents && !loadError && (
          <p role="status" className="text-ink-muted">
            Loading documents...
          </p>
        )}
        {documents?.length === 0 && (
          <EmptyState title="No documents yet">Add the reports, specifications or notes this project is about.</EmptyState>
        )}
        {documents && documents.length > 0 && (
          <ul className="divide-y divide-line border-y border-line">
            {documents.map((document) => (
              <DocumentItem key={document.document_id} document={document} onChanged={load} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
