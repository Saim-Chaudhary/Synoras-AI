"use client";

import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import GraphView from "@/components/graph/graph-view";
import DocumentRow from "@/components/knowledge/document-row";
import SearchResults from "@/components/knowledge/search-results";
import Mascot, { type MascotState } from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { ApiError } from "@/lib/api";
import {
  buildDocumentGraph,
  deleteDocument,
  listDocuments,
  reindexDocument,
  searchDocuments,
  uploadDocument,
  type KnowledgeDocument,
  type SearchHit,
} from "@/lib/documents";
import { useLoad } from "@/lib/use-load";

const POLL_MS = 1500; // how often to ask for progress while something is being indexed
const FLASH_MS = 5000; // how long the mascot stays happy or sorry

// What a document is busy with: "reading" (indexing or graph), "done" (graph ready), "failed" or "rest".
function stage(document: KnowledgeDocument): "reading" | "done" | "failed" | "rest" {
  const { status, graph_status } = document;
  if (status === "Processing" || graph_status === "Extracting") return "reading";
  if (graph_status === "Pending" && !document.graph_error) return "reading";
  if (status === "Failed" || graph_status === "Failed") return "failed";
  return graph_status === "Ready" ? "done" : "rest";
}

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

// The page /knowledge: my uploaded documents, their indexing progress, and a search box.
export default function KnowledgePage() {
  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [flash, setFlash] = useState<"saved" | "error" | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [showMascot] = useShowMascot();
  const picker = useRef<HTMLInputElement>(null);
  const statuses = useRef(new Map<number, string>()); // what we saw last, to notice a change

  // Every fresh list or changed document passes through here, so the mascot sees each change once.
  const noticeChanges = useCallback((list: KnowledgeDocument[]) => {
    for (const document of list) {
      const before = statuses.current.get(document.document_id);
      const now = stage(document);
      if (before === "reading" && now === "done") setFlash("saved");
      if (before === "reading" && now === "failed") setFlash("error");
      statuses.current.set(document.document_id, now);
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const list = await listDocuments();
      noticeChanges(list);
      setDocuments(list);
      setLoadError(null);
    } catch (error) {
      setLoadError(errorText(error));
    }
  }, [noticeChanges]);
  useLoad(load);

  const reading = documents?.some((d) => stage(d) === "reading") ?? false;
  // a graph that waits for a free limit (Pending) is still worth asking about, only less often
  const waiting = documents?.some((d) => d.graph_status === "Pending") ?? false;
  const processing = reading || waiting;
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(() => void load(), reading ? POLL_MS : POLL_MS * 10);
    return () => clearInterval(timer);
  }, [processing, reading, load]);

  useEffect(() => {
    if (!flash) return;
    const timer = setTimeout(() => setFlash(null), FLASH_MS);
    return () => clearTimeout(timer);
  }, [flash]);

  // A new or re-queued document: remember it as busy so its end is noticed.
  function put(document: KnowledgeDocument) {
    statuses.current.set(document.document_id, "reading");
    noticeChanges([document]); // it may already be finished (or have failed to queue)
    setDocuments((list) => {
      const others = (list ?? []).filter((d) => d.document_id !== document.document_id);
      return [document, ...others].sort((a, b) => b.document_id - a.document_id);
    });
  }

  async function onFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = ""; // so the same file can be chosen again
    if (files.length === 0) return;
    setUploadError(null);
    setUploading(true);
    const problems: string[] = [];
    for (const file of files) {
      try {
        put(await uploadDocument(file));
      } catch (error) {
        problems.push(`${file.name}: ${errorText(error)}`);
      }
    }
    setUploading(false);
    if (problems.length) {
      setUploadError(problems.join(" "));
      setFlash("error");
    }
  }

  async function reindex(documentId: number): Promise<string | null> {
    try {
      put(await reindexDocument(documentId));
      return null;
    } catch (error) {
      return errorText(error);
    }
  }

  async function buildGraph(documentId: number): Promise<string | null> {
    try {
      put(await buildDocumentGraph(documentId));
      return null;
    } catch (error) {
      return errorText(error);
    }
  }

  async function remove(documentId: number): Promise<string | null> {
    try {
      await deleteDocument(documentId);
    } catch (error) {
      return errorText(error);
    }
    setDocuments((list) => (list ?? []).filter((d) => d.document_id !== documentId));
    setHits((list) => list?.filter((h) => h.document_id !== documentId) ?? null);
    return null;
  }

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    if (!query.trim() || searching) return;
    setSearching(true);
    setSearchError(null);
    try {
      setHits(await searchDocuments(query.trim()));
    } catch (error) {
      setHits(null);
      setSearchError(errorText(error));
    } finally {
      setSearching(false);
    }
  }

  const mascot: MascotState = flash ?? (uploading || reading ? "thinking" : "idle");
  // The graph is loaded again when a document's graph finishes or a document goes away.
  const graphKey = (documents ?? [])
    .filter((d) => d.graph_status !== "Extracting")
    .map((d) => `${d.document_id}:${d.entity_count}:${d.relation_count}`)
    .join(",");

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Knowledge Base</h1>
          <p className="mt-1 text-ink-muted">Upload your documents, then search what is in them.</p>
          <input
            ref={picker}
            type="file"
            multiple
            accept=".pdf,.txt,.md"
            onChange={onFiles}
            className="sr-only"
            tabIndex={-1}
            aria-label="Choose files to upload"
          />
          <button
            type="button"
            disabled={uploading}
            onClick={() => picker.current?.click()}
            className={buttonClass("primary", "mt-4")}
          >
            {uploading ? "Uploading..." : "Upload files"}
          </button>
          <p className="mt-2 text-sm text-ink-faint">PDF, TXT or Markdown, up to 20 MB each.</p>
          <p className="mt-1 text-sm text-ink-faint">
            Building the knowledge graph sends the text to the extraction model (by default a cloud service).
          </p>
        </div>
        {showMascot && <Mascot state={mascot} size={96} interactive />}
      </div>

      {uploadError && (
        <p role="alert" className="mt-4 rounded-card border border-danger-line bg-danger-soft p-3 text-sm text-danger">
          {uploadError}
        </p>
      )}

      <section aria-label="Documents" className="mt-8">
        {loadError && (
          <div role="alert" className="mb-3 rounded-card border border-danger-line bg-danger-soft p-3 text-sm">
            <p className="text-danger">{loadError}</p>
            <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-2")}>
              Try again
            </button>
          </div>
        )}
        {documents === null && !loadError && (
          <p role="status" className="text-ink-muted">
            Loading documents...
          </p>
        )}
        {documents?.length === 0 && (
          <p className="rounded-card border border-line bg-raised p-6 text-center text-ink-muted">
            No documents yet. Upload one to start your knowledge base.
          </p>
        )}
        <ul className="space-y-3">
          {documents?.map((document) => (
            <DocumentRow key={document.document_id} document={document} onReindex={reindex} onDelete={remove} onBuildGraph={buildGraph} />
          ))}
        </ul>
      </section>

      <section aria-labelledby="graph-heading" className="mt-10">
        <h2 id="graph-heading" className="text-lg font-semibold text-ink">
          Knowledge graph
        </h2>
        <div className="mt-3">
          {documents !== null && (
            <GraphView limit={400} refreshKey={graphKey} mascot={mascot} canvasClass="h-[32rem] max-h-[70dvh]" />
          )}
        </div>
      </section>

      <section aria-labelledby="search-heading" className="mt-10">
        <h2 id="search-heading" className="text-lg font-semibold text-ink">
          Search
        </h2>
        <p className="mt-1 text-sm text-ink-muted">
          Finds the pieces closest in meaning to your words. No answer is written yet.
        </p>
        <form onSubmit={onSearch} className="mt-3 flex gap-2">
          <input
            type="search"
            aria-label="Search your documents"
            value={query}
            maxLength={1000}
            onChange={(event) => setQuery(event.target.value)}
            className="min-h-10 min-w-0 flex-1 rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
          <button type="submit" disabled={searching || !query.trim()} className={buttonClass("secondary")}>
            {searching ? "Searching..." : "Search"}
          </button>
        </form>
        {searchError && (
          <p role="alert" className="mt-3 text-sm text-danger">
            {searchError}
          </p>
        )}
        {hits && <SearchResults hits={hits} />}
      </section>
    </div>
  );
}
