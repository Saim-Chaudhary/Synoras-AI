"use client";

// Under a reply from the knowledge base: the cited sources (press one to read the passage),
// the other passages searched, and a button to see the answer's part of the graph.

import { useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import type { Retrieval, ReplySource } from "@/lib/chats";
import { getPassage, type Passage } from "@/lib/documents";

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

function label(source: ReplySource): string {
  return `[${source.number}] ${source.file_name}${source.page_no === null ? "" : `, page ${source.page_no}`}`;
}

export function retrievalSummary(retrieval: Retrieval): string {
  if (retrieval.mode === "none") return "knowledge base: nothing to search";
  const how =
    retrieval.mode === "graph"
      ? `graph search (${plural(retrieval.entity_count, "entity", "entities")}, ${plural(retrieval.relation_count, "relation", "relations")})`
      : "similarity search";
  const cited = retrieval.sources.filter((s) => s.cited).length;
  return `knowledge base: ${how} · ${cited} of ${plural(retrieval.sources.length, "section", "sections")} cited`;
}

// The passage behind one citation. It is read from the document when asked for.
function PassagePanel({ source, onClose }: { source: ReplySource; onClose: () => void }) {
  const [passage, setPassage] = useState<Passage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    const request = source.chunk_id
      ? getPassage(source.chunk_id)
      : Promise.reject(new ApiError(404, "This source is no longer available."));
    request.then(
      (found) => current && setPassage(found),
      (problem: unknown) => current && setError(problem instanceof ApiError ? problem.message : "Could not load it."),
    );
    return () => {
      current = false;
    };
  }, [source.chunk_id]);

  return (
    <section aria-label={`Source ${source.number}`} className="mt-2 rounded-card border border-line bg-sidebar p-3" data-testid="passage">
      <div className="flex items-start justify-between gap-2">
        <p className="break-words font-medium text-ink">{label(source)}</p>
        <button type="button" onClick={onClose} className={buttonClass("quiet", "!px-2")}>
          Close
        </button>
      </div>
      {error && <p className="text-ink-muted">{error}</p>}
      {!error && !passage && <p className="text-ink-muted">Loading...</p>}
      {passage && (
        <blockquote className="max-h-64 overflow-y-auto whitespace-pre-wrap break-words border-l-2 border-line pl-3 text-ink-muted">
          {passage.text}
        </blockquote>
      )}
    </section>
  );
}

type Props = {
  retrieval: Retrieval;
  open: number | null; // the source number being read
  onOpen: (number: number | null) => void;
  onShowGraph?: () => void;
};

export default function ReplySources({ retrieval, open, onOpen, onShowGraph }: Props) {
  const cited = retrieval.sources.filter((s) => s.cited);
  const others = retrieval.sources.filter((s) => !s.cited);
  const reading = retrieval.sources.find((s) => s.number === open);
  if (retrieval.sources.length === 0) return null;

  const item = (source: ReplySource) => (
    <li key={source.number}>
      <button
        type="button"
        onClick={() => onOpen(source.number)}
        className="min-h-10 w-full break-words rounded-control px-1 text-left hover:bg-surface-hover"
      >
        {label(source)}
      </button>
    </li>
  );

  return (
    <div className="rounded-card border border-line bg-raised px-3 py-2 text-sm" data-testid="reply-sources">
      {cited.length > 0 ? (
        <>
          <p className="font-medium text-ink">Sources</p>
          <ul className="text-ink-muted">{cited.map(item)}</ul>
        </>
      ) : (
        <p className="text-ink-muted">The answer cites no source.</p>
      )}
      {others.length > 0 && (
        <details className="mt-1">
          <summary className="min-h-10 cursor-pointer py-2 text-ink-faint">Also searched ({others.length})</summary>
          <ul className="text-ink-faint">{others.map(item)}</ul>
        </details>
      )}
      {reading && <PassagePanel key={reading.number} source={reading} onClose={() => onOpen(null)} />}
      {onShowGraph && retrieval.mode === "graph" && (
        <button type="button" onClick={onShowGraph} className={buttonClass("quiet", "mt-1 !px-2")}>
          Show in graph
        </button>
      )}
    </div>
  );
}
