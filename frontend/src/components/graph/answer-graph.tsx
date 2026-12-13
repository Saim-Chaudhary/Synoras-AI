"use client";

// The chat's side panel: only the small part of the graph that ONE answer used (decisions A45).
// While the answer is being written it grows from the stream events; afterwards it is loaded
// from the server, so it is the same after a reload.

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { buttonClass } from "@/components/button";
import { EmptyGraphArt } from "@/components/illustrations/empty-states";
import Mascot, { type MascotState } from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { ApiError } from "@/lib/api";
import { answerGraph, setGraphFocus, type FocusGraph, type GraphTrace } from "@/lib/graph";

import GraphCanvas from "./graph-canvas";
import { TYPES } from "./graph-types";
import TypeMark from "./type-mark";

type Props = {
  messageId: number | null; // the saved answer to show
  trace: GraphTrace | null; // what the answer being written has touched so far
  mascot: MascotState;
};

export default function AnswerGraph({ messageId, trace, mascot }: Props) {
  const router = useRouter();
  const [loaded, setLoaded] = useState<{ id: number; graph: FocusGraph } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [showMascot] = useShowMascot();

  useEffect(() => {
    if (messageId === null) return;
    let current = true;
    answerGraph(messageId).then(
      (graph) => {
        if (!current) return;
        setLoaded({ id: messageId, graph });
        setError(null);
      },
      (problem: unknown) => current && setError(problem instanceof ApiError ? problem.message : "Could not load the graph."),
    );
    return () => {
      current = false;
    };
  }, [messageId]);

  const graph = messageId !== null && loaded?.id === messageId ? loaded.graph : null;

  const { nodes, edges, highlight } = useMemo(() => {
    if (graph) {
      return {
        nodes: graph.entities.map((e) => ({ id: e.entity_id, name: e.name, type: e.entity_type, importance: e.importance })),
        edges: graph.relations.map((r) => ({
          id: r.relation_id,
          source: r.source_entity_id,
          target: r.target_entity_id,
          label: r.relation_type,
          linked: r.linked,
        })),
        highlight: {
          seeds: [],
          nodes: graph.used_entity_ids,
          edges: graph.relations
            .filter((r) => graph.used_entity_ids.includes(r.source_entity_id) && graph.used_entity_ids.includes(r.target_entity_id))
            .map((r) => r.relation_id),
        },
      };
    }
    return {
      nodes: (trace?.entities ?? []).map((e) => ({ id: e.entity_id, name: e.name, type: e.entity_type })),
      edges: (trace?.relations ?? []).map((r) => ({ id: r.relation_id, source: r.source, target: r.target, label: r.label })),
      highlight: trace && {
        seeds: trace.seeds,
        nodes: trace.entities.map((e) => e.entity_id),
        edges: trace.relations.map((r) => r.relation_id),
      },
    };
  }, [graph, trace]);

  if (error && messageId !== null) {
    return (
      <p role="alert" className="text-sm text-danger">
        {error}
      </p>
    );
  }
  if (nodes.length === 0) {
    return (
      <div className="flex flex-col items-center gap-2 py-6 text-center">
        {showMascot ? <Mascot state={mascot} size={96} /> : <EmptyGraphArt className="h-24 w-auto" />}
        <p className="font-medium text-ink">{messageId !== null && !graph ? "Loading..." : "Nothing to show yet"}</p>
        <p className="text-sm text-ink-muted">Ask a question with documents switched on. The part of the graph the answer uses appears here.</p>
      </div>
    );
  }

  const detail = graph?.entities.find((e) => e.entity_id === selected) ?? null;
  const present = TYPES.filter((type) => nodes.some((node) => node.type === type));
  return (
    <div className="flex flex-col gap-3">
      <p role="status" className="text-sm text-ink-muted">
        {graph ? `This answer used ${graph.used_entity_ids.length} entities (outlined).` : `Searching: ${nodes.length} entities so far.`}
        {graph?.truncated && " Only the closest are shown."}
      </p>
      <GraphCanvas nodes={nodes} edges={edges} highlight={highlight} selected={selected} onSelect={setSelected} className="h-[45dvh] min-h-64" />
      <ul aria-label="Entity types" className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-muted">
        {present.map((type) => (
          <li key={type} className="flex items-center gap-1">
            <TypeMark type={type} />
            {type}
          </li>
        ))}
      </ul>
      {graph && (
        <>
          <label className="text-sm text-ink-muted">
            Entity
            <select
              value={selected ?? ""}
              onChange={(event) => setSelected(event.target.value ? Number(event.target.value) : null)}
              className="mt-1 block min-h-10 w-full rounded-control border border-line-strong bg-raised px-2 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
            >
              <option value="">Choose an entity...</option>
              {[...graph.entities]
                .sort((a, b) => a.name.localeCompare(b.name))
                .map((e) => (
                  <option key={e.entity_id} value={e.entity_id}>
                    {e.name}
                  </option>
                ))}
            </select>
          </label>
          {detail && (
            <div className="rounded-card border border-line bg-raised p-3 text-sm" data-testid="entity-detail">
              <p className="break-words font-medium text-ink">{detail.name}</p>
              <p className="text-ink-faint">{detail.entity_type}</p>
              {detail.description && <p className="mt-1 text-ink-muted">{detail.description}</p>}
              <p className="mt-2 break-words text-ink-muted">From: {detail.documents.join(", ") || "unknown"}</p>
            </div>
          )}
          <button
            type="button"
            onClick={() => {
              setGraphFocus(graph.used_entity_ids);
              router.push("/knowledge");
            }}
            className={buttonClass("secondary")}
          >
            Open in Knowledge Base
          </button>
        </>
      )}
    </div>
  );
}
