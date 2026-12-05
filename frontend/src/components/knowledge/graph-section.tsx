"use client";

// The knowledge graph part of one document: progress, counts, build or retry, and a simple list.

import { useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import { getDocumentGraph, type DocumentGraph, type KnowledgeDocument } from "@/lib/documents";

type Props = {
  document: KnowledgeDocument;
  busy: boolean;
  onBuild: () => void;
};

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

export default function GraphSection({ document, busy, onBuild }: Props) {
  const { document_id, file_name, graph_status, graph_error, chunk_count, extracted_count } = document;
  const { entity_count, relation_count } = document;
  const [open, setOpen] = useState(false);
  const [graph, setGraph] = useState<DocumentGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Load the list when it is opened, and again whenever the counts change.
  useEffect(() => {
    if (!open) return;
    let current = true;
    getDocumentGraph(document_id)
      .then((result) => {
        if (!current) return;
        setGraph(result);
        setError(null);
      })
      .catch((problem: unknown) => {
        if (current) setError(problem instanceof ApiError ? problem.message : "Could not load the list.");
      });
    return () => {
      current = false;
    };
  }, [open, document_id, entity_count, relation_count]);

  const names = new Map(graph?.entities.map((entity) => [entity.entity_id, entity.name]));

  return (
    <div className="mt-3 border-t border-line pt-3 text-sm">
      <p className="text-ink">
        <span className="font-medium">Knowledge graph:</span>{" "}
        {graph_status === null && "not built"}
        {graph_status === "Pending" && "waiting"}
        {graph_status === "Extracting" && `extracting, ${extracted_count} of ${chunk_count} pieces`}
        {graph_status === "Ready" && "ready"}
        {graph_status === "Failed" && "incomplete"}
      </p>
      {graph_status === "Extracting" && (
        <progress
          value={extracted_count}
          max={chunk_count || 1}
          aria-label={`Building the graph of ${file_name}`}
          className="h-1.5 w-full accent-accent"
        />
      )}
      {(entity_count > 0 || graph_status === "Ready") && (
        <p className="text-ink-muted">
          {plural(entity_count, "entity", "entities")} and {plural(relation_count, "relation", "relations")} found
        </p>
      )}
      {graph_error && <p className={graph_status === "Failed" ? "text-danger" : "text-ink-muted"}>{graph_error}</p>}

      <div className="mt-1 flex flex-wrap gap-2">
        {graph_status !== "Ready" && graph_status !== "Extracting" && (
          <button type="button" disabled={busy} onClick={onBuild} className={buttonClass("quiet", "!px-2")}>
            {graph_status === null ? "Build graph" : "Retry graph"}
          </button>
        )}
        {entity_count > 0 && (
          <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={buttonClass("quiet", "!px-2")}>
            {open ? "Hide list" : "Show list"}
          </button>
        )}
      </div>

      {open && (
        <div className="mt-2">
          {error && (
            <p role="alert" className="text-danger">
              {error}
            </p>
          )}
          {graph && (
            <>
              <h3 className="font-medium text-ink">Entities</h3>
              <ul className="mt-1 space-y-1">
                {graph.entities.map((entity) => (
                  <li key={entity.entity_id} className="break-words text-ink-muted">
                    <span className="text-ink">{entity.name}</span> ({entity.entity_type})
                    {entity.description && `: ${entity.description}`}
                  </li>
                ))}
              </ul>
              <h3 className="mt-3 font-medium text-ink">Relations</h3>
              <ul className="mt-1 space-y-1">
                {graph.relations.map((relation) => (
                  <li key={relation.relation_id} className="break-words text-ink-muted">
                    <span className="text-ink">{names.get(relation.source_entity_id)}</span> {relation.relation_type}{" "}
                    <span className="text-ink">{names.get(relation.target_entity_id)}</span>
                  </li>
                ))}
              </ul>
              {graph.relations.length === 0 && <p className="text-ink-muted">None found.</p>}
            </>
          )}
        </div>
      )}
    </div>
  );
}
