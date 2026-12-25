"use client";

// The page /knowledge: collections on the left; Documents, Graph and Search tabs (decisions A44).

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";

import { buttonClass } from "@/components/button";
import { setChatDraft } from "@/components/chat/chat-draft";
import { useChat } from "@/components/chat/chat-provider";
import { writeScope, type Scope as ChatScope } from "@/components/chat/use-scope";
import CollectionsPanel, { type Scope } from "@/components/knowledge/collections-panel";
import { chipStatus, type RowActions } from "@/components/knowledge/document-row";
import DocumentsTab from "@/components/knowledge/documents-tab";
import GraphTab from "@/components/knowledge/graph-tab";
import SearchTab from "@/components/knowledge/search-tab";
import Mascot, { type MascotState } from "@/components/mascot/mascot";
import { PageFrame } from "@/components/page/page-frame";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { emitMascotEvent } from "@/lib/mascot-life";
import { ApiError } from "@/lib/api";
import {
  createCollection,
  deleteCollection,
  listCollections,
  renameCollection,
  type CollectionList,
} from "@/lib/collections";
import {
  buildDocumentGraph,
  deleteDocument,
  listDocuments,
  moveDocument,
  rebuildDocumentGraph,
  reindexDocument,
  uploadDocument,
  type KnowledgeDocument,
} from "@/lib/documents";
import { graphHealth, takeGraphFocus, type Health } from "@/lib/graph";
import { useLoad } from "@/lib/use-load";

const POLL_MS = 1500; // how often to ask for progress while something is being worked on
const FLASH_MS = 5000; // how long the mascot stays happy or sorry
const TABS = ["Documents", "Graph", "Search"] as const;
type Tab = (typeof TABS)[number];

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

// Indexing or building (a graph waiting for a free limit does not count as busy).
function working(document: KnowledgeDocument): boolean {
  const chip = chipStatus(document);
  return chip === "Indexing" || (chip === "Building graph" && !document.graph_error);
}

export default function KnowledgePage() {
  const router = useRouter();
  const { newChat } = useChat();
  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [collections, setCollections] = useState<CollectionList | null>(null);
  const [health, setHealth] = useState(new Map<number, Health>());
  const [scope, setScope] = useState<Scope>("all");
  const [tab, setTab] = useState<Tab>("Documents");
  const [graphDocument, setGraphDocument] = useState<number | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<string[]>([]);
  const [flash, setFlash] = useState<"saved" | "error" | null>(null);
  const [fromAnswer, setFromAnswer] = useState<number[]>([]); // "Open in Knowledge Base"

  useEffect(() => {
    const timer = setTimeout(() => {
      const ids = takeGraphFocus();
      if (!ids.length) return;
      setFromAnswer(ids);
      setTab("Graph");
    }, 0);
    return () => clearTimeout(timer);
  }, []);
  const [showMascot] = useShowMascot();
  const before = useRef(new Map<number, boolean>()); // was it busy last time we looked?

  const load = useCallback(async () => {
    try {
      const [list, groups, report] = await Promise.all([listDocuments(), listCollections(), graphHealth()]);
      for (const document of list) {
        // something just finished: the mascot reacts once
        if (before.current.get(document.document_id) && !working(document)) {
          setFlash(chipStatus(document) === "Failed" ? "error" : "saved");
          if (chipStatus(document) !== "Failed") emitMascotEvent("document_indexed");
        }
        before.current.set(document.document_id, working(document));
      }
      setDocuments(list);
      setCollections(groups);
      setHealth(new Map(report.documents.map((d) => [d.document_id, d])));
      setLoadError(null);
    } catch (error) {
      setLoadError(errorText(error));
    }
  }, []);
  useLoad(load);

  const busy = documents?.some(working) ?? false;
  const waiting = documents?.some((d) => d.graph_status === "Pending") ?? false;
  useEffect(() => {
    if (!busy && !waiting) return;
    const timer = setInterval(() => void load(), busy ? POLL_MS : POLL_MS * 10);
    return () => clearInterval(timer);
  }, [busy, waiting, load]);

  useEffect(() => {
    if (!flash) return;
    const timer = setTimeout(() => setFlash(null), FLASH_MS);
    return () => clearTimeout(timer);
  }, [flash]);

  // Run a change, load again, and give back an error message (or null).
  async function change(action: () => Promise<unknown>): Promise<string | null> {
    try {
      await action();
      await load();
      return null;
    } catch (error) {
      await load(); // part of it may have happened
      return errorText(error);
    }
  }

  // After a change the document is busy: remember that, so its end is noticed.
  function started(documentId: number) {
    before.current.set(documentId, true);
  }

  async function upload(files: File[]) {
    setUploadError(null);
    const problems: string[] = [];
    const collection = typeof scope === "number" ? scope : null;
    setUploading(files.map((f) => f.name));
    for (const file of files) {
      try {
        const uploaded = await uploadDocument(file, collection);
        started(uploaded.document_id);
      } catch (error) {
        problems.push(`${file.name}: ${errorText(error)}`);
      }
      setUploading((names) => names.filter((n) => n !== file.name));
      await load();
    }
    if (problems.length) {
      setUploadError(problems.join(" "));
      setFlash("error");
    }
  }

  // A new chat with the knowledge base on and the question already started.
  function askInChat(draft: string, scope: ChatScope) {
    newChat();
    writeScope(null, scope);
    setChatDraft(draft);
    router.push("/chat");
  }

  const actions: RowActions = {
    useInChat: (item) =>
      askInChat(`About "${item.file_name}": `, { mode: "documents", documentIds: [item.document_id] }),
    move: (ids, collectionId) =>
      change(async () => {
        for (const id of ids) await moveDocument(id, collectionId);
      }),
    reindex: (id) =>
      change(async () => {
        await reindexDocument(id);
        started(id);
      }),
    retryGraph: (id) =>
      change(async () => {
        await buildDocumentGraph(id);
        started(id);
      }),
    rebuild: (id) =>
      change(async () => {
        await rebuildDocumentGraph(id);
        started(id);
      }),
    remove: (ids) =>
      change(async () => {
        for (const id of ids) await deleteDocument(id);
      }),
    viewGraph: (id) => {
      setGraphDocument(id);
      setTab("Graph");
    },
  };

  function tabKeys(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const step = event.key === "ArrowRight" ? 1 : -1;
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length];
    setTab(next);
    window.document.getElementById(`tab-${next}`)?.focus();
  }

  const mascot: MascotState = flash ?? (uploading.length || busy ? "thinking" : "idle");

  if (!documents || !collections) {
    return (
      <div className="px-4 py-8 sm:px-6">
        {loadError ? (
          <div role="alert" className="max-w-md rounded-card border border-danger-line bg-danger-soft p-4">
            <p className="text-danger">{loadError}</p>
            <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-3")}>
              Try again
            </button>
          </div>
        ) : (
          <p role="status" className="text-ink-muted">
            Loading your knowledge base...
          </p>
        )}
      </div>
    );
  }

  // a deleted collection falls back to "All documents"
  const current: Scope =
    typeof scope === "number" && !collections.collections.some((c) => c.collection_id === scope) ? "all" : scope;
  const shown = documents.filter((d) =>
    current === "all" ? true : current === "unsorted" ? d.collection_id === null : d.collection_id === current,
  );
  const meter =
    typeof current === "number"
      ? { used: shown.length, max: collections.max_per_collection, label: "Documents in this collection" }
      : { used: collections.total_documents, max: collections.max_documents, label: "Documents in your knowledge base" };
  const graphKey = documents.map((d) => `${d.document_id}:${d.entity_count}:${d.relation_count}:${d.collection_id}`).join(",");

  return (
    <PageFrame width="wide">
      <div className="flex items-center justify-between gap-4 pb-2">
        <div className="min-w-0">
          <h1 className="text-3xl font-bold text-ink">Knowledge Base</h1>
          <p className="mt-1.5 text-ink-muted">Your documents, what is in them, and how it connects.</p>
        </div>
        {showMascot && <Mascot state={mascot} size={64} interactive />}
      </div>

      {(loadError || uploadError) && (
        <p role="alert" className="mt-3 rounded-card border border-danger-line bg-danger-soft p-3 text-sm text-danger">
          {uploadError ?? loadError}
        </p>
      )}

      <div className="mt-4 space-y-5">
        <CollectionsPanel
          list={collections}
          scope={current}
          onScope={(next) => {
            setScope(next);
            setGraphDocument(null);
          }}
          onCreate={(name) => change(() => createCollection(name))}
          onRename={(id, name) => change(() => renameCollection(id, name))}
          onDelete={(id, keep) => change(() => deleteCollection(id, keep))}
        />

        <div className="min-w-0">
          <div role="tablist" aria-label="Knowledge base views" className="flex gap-1 border-b border-line">
            {TABS.map((name) => (
              <button
                key={name}
                id={`tab-${name}`}
                type="button"
                role="tab"
                aria-selected={tab === name}
                aria-controls="knowledge-tabpanel"
                tabIndex={tab === name ? 0 : -1}
                onKeyDown={tabKeys}
                onClick={() => {
                  setTab(name);
                  if (name !== "Graph") setGraphDocument(null);
                }}
                className={`-mb-px min-h-11 border-b-2 px-4 text-sm ${
                  tab === name ? "border-accent font-semibold text-accent" : "border-transparent text-ink-muted hover:text-ink"
                }`}
              >
                {name}
              </button>
            ))}
          </div>

          <div id="knowledge-tabpanel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="pt-5">
            {tab === "Documents" && (
              <DocumentsTab
                documents={shown}
                health={health}
                collections={collections.collections}
                meter={meter}
                maxUploadMb={collections.max_upload_mb}
                uploading={uploading}
                onFiles={(files) => void upload(files)}
                actions={actions}
              />
            )}
            {tab === "Graph" && (
              <GraphTab
                key={`${current}-${graphDocument}-${fromAnswer.join()}`}
                scope={current}
                documents={shown}
                onlyDocument={graphDocument}
                refreshKey={graphKey}
                mascot={mascot}
                onAsk={(name) => askInChat(`Explain what my documents say about "${name}".`, { mode: "all" })}
                fromAnswer={fromAnswer}
                onLeaveAnswer={() => setFromAnswer([])}
              />
            )}
            {tab === "Search" && <SearchTab />}
          </div>
        </div>
      </div>
    </PageFrame>
  );
}
