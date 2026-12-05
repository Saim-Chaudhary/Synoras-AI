"use client";

// The knowledge graph with its legend, the details of a selected entity, and the empty state.
// Used in the chat's side panel (with the highlight of an answer) and on the Knowledge Base page.

import { useCallback, useMemo, useState } from "react";

import { buttonClass } from "@/components/button";
import { EmptyGraphArt } from "@/components/illustrations/empty-states";
import Mascot, { type MascotState } from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { ApiError } from "@/lib/api";
import { getEntity, getGraph, type GraphNode, type GraphTrace, type UserGraph } from "@/lib/graph";
import { useLoad } from "@/lib/use-load";

import GraphCanvas, { type Highlight } from "./graph-canvas";
import { TYPE_DOT, TYPES } from "./graph-types";

type Props = {
  limit: number; // most entities to ask for
  refreshKey?: string; // change it to load the graph again
  trace?: GraphTrace | null; // what the current answer used
  mascot?: MascotState; // for the empty state
  canvasClass?: string;
};

export default function GraphView({ limit, refreshKey = "", trace = null, mascot = "idle", canvasClass = "h-96" }: Props) {
  const [graph, setGraph] = useState<UserGraph | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [fetched, setFetched] = useState<GraphNode | null>(null); // details of an entity not in `graph`
  const [showMascot] = useShowMascot();

  const load = useCallback(async () => {
    try {
      void refreshKey; // a new key means: load again
      setGraph(await getGraph(limit));
      setError(null);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Could not load the graph.");
    }
  }, [limit, refreshKey]);
  useLoad(load);

  // The graph from the server, plus anything the answer touched that is not in it.
  const { nodes, edges } = useMemo(() => {
    const nodes = new Map(
      (graph?.entities ?? []).map((e) => [e.entity_id, { id: e.entity_id, name: e.name, type: e.entity_type }]),
    );
    const edges = new Map(
      (graph?.relations ?? []).map((r) => [
        r.relation_id,
        { id: r.relation_id, source: r.source_entity_id, target: r.target_entity_id, label: r.relation_type },
      ]),
    );
    for (const e of trace?.entities ?? []) {
      if (!nodes.has(e.entity_id)) nodes.set(e.entity_id, { id: e.entity_id, name: e.name, type: e.entity_type });
    }
    for (const r of trace?.relations ?? []) {
      if (!edges.has(r.relation_id)) {
        edges.set(r.relation_id, { id: r.relation_id, source: r.source, target: r.target, label: r.label });
      }
    }
    return { nodes: [...nodes.values()], edges: [...edges.values()] };
  }, [graph, trace]);

  const highlight: Highlight = useMemo(
    () =>
      trace && {
        seeds: trace.seeds,
        nodes: [...trace.seeds, ...trace.entities.map((e) => e.entity_id)],
        edges: trace.relations.map((r) => r.relation_id),
      },
    [trace],
  );

  function choose(entityId: number | null) {
    setSelected(entityId);
    setFetched(null);
    if (entityId !== null && !graph?.entities.some((e) => e.entity_id === entityId)) {
      getEntity(entityId).then(setFetched, () => setFetched(null));
    }
  }

  const detail =
    selected === null ? null : (graph?.entities.find((e) => e.entity_id === selected) ?? fetched);

  if (error) {
    return (
      <div role="alert" className="rounded-card border border-danger-line bg-danger-soft p-3 text-sm">
        <p className="text-danger">{error}</p>
        <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-2")}>
          Try again
        </button>
      </div>
    );
  }
  if (!graph) {
    return (
      <p role="status" className="text-sm text-ink-muted">
        Loading the graph...
      </p>
    );
  }
  if (nodes.length === 0) {
    return (
      <div className="flex flex-col items-center gap-2 py-6 text-center">
        {showMascot ? <Mascot state={mascot} size={96} /> : <EmptyGraphArt className="h-24 w-auto" />}
        <p className="font-medium text-ink">No knowledge graph yet</p>
        <p className="text-sm text-ink-muted">Upload a document on the Knowledge Base page. Its graph will show here.</p>
      </div>
    );
  }

  const present = TYPES.filter((type) => nodes.some((node) => node.type === type));
  return (
    <div className="flex flex-col gap-3">
      {/* The names of the entities used, for people who cannot see the drawing. */}
      <p className="text-sm text-ink-muted" role="status">
        {trace && trace.entities.length > 0
          ? `This answer used ${trace.entities.length} entities and ${trace.relations.length} relations (highlighted).`
          : "Select an entity to see where it comes from."}
      </p>
      <GraphCanvas
        nodes={nodes}
        edges={edges}
        highlight={highlight}
        selected={selected}
        onSelect={choose}
        className={canvasClass}
      />
      <ul aria-label="Entity types" className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-muted">
        {present.map((type) => (
          <li key={type} className="flex items-center gap-1">
            <span aria-hidden="true" className={`size-2.5 rounded-full ${TYPE_DOT[type]}`} />
            {type}
          </li>
        ))}
      </ul>
      {graph.total_entities > graph.entities.length && (
        <p className="text-xs text-ink-faint">
          Showing the {graph.entities.length} most connected of {graph.total_entities} entities.
        </p>
      )}

      {/* Also the keyboard way to pick an entity: the canvas itself cannot be tabbed through. */}
      <label className="text-sm text-ink-muted">
        Entity
        <select
          value={selected ?? ""}
          onChange={(event) => choose(event.target.value ? Number(event.target.value) : null)}
          className="mt-1 block min-h-10 w-full rounded-control border border-line-strong bg-raised px-2 text-base text-ink"
        >
          <option value="">Choose an entity...</option>
          {[...nodes]
            .sort((a, b) => a.name.localeCompare(b.name))
            .map((node) => (
              <option key={node.id} value={node.id}>
                {node.name}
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
    </div>
  );
}
