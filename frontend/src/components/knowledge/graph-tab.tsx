"use client";

// The Graph tab: overview first, then filter, then one entity's neighbourhood and its details.

import { useCallback, useMemo, useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import GraphCanvas from "@/components/graph/graph-canvas";
import { TYPES } from "@/components/graph/graph-types";
import TypeMark from "@/components/graph/type-mark";
import { EmptyGraphArt } from "@/components/illustrations/empty-states";
import Mascot, { type MascotState } from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { ApiError } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/documents";
import {
  deleteUnconnected,
  focusGraph,
  getEntity,
  graphHealth,
  viewGraph,
  type EntityDetail,
  type Health,
  type UserGraph,
} from "@/lib/graph";
import { useLoad } from "@/lib/use-load";

import EntityCard from "./entity-card";
import EntitySearch from "./entity-search";

type Props = {
  scope: "all" | "unsorted" | number; // the collection chosen on the left
  documents: KnowledgeDocument[]; // the documents of that scope
  onlyDocument: number | null; // set when "View graph" was pressed on one document
  refreshKey: string;
  mascot: MascotState;
  onAsk: (name: string) => void;
  fromAnswer: number[]; // show just these (opened from a chat answer)
  onLeaveAnswer: () => void;
};

// Just the entities of a chat answer, in the shape of a normal view.
async function answerView(entityIds: number[]): Promise<UserGraph> {
  const found = await focusGraph(entityIds);
  return {
    entities: found.entities,
    relations: found.relations,
    total_entities: found.entities.length,
    total_relations: found.relations.length,
    matching_entities: found.entities.length,
    truncated: found.truncated,
    max_nodes: found.entities.length,
    documents: [],
    mentions: [],
  };
}

const CHIP = "inline-flex min-h-10 items-center gap-1.5 rounded-full border px-3 text-sm";

function chipClass(on: boolean): string {
  return `${CHIP} ${on ? "border-accent bg-accent-soft font-semibold text-ink" : "border-line-strong text-ink-muted"}`;
}

function toggled<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

export default function GraphTab(props: Props) {
  const { scope, documents, onlyDocument, refreshKey, mascot, onAsk, fromAnswer, onLeaveAnswer } = props;
  const [chosenDocuments, setChosenDocuments] = useState<number[]>(onlyDocument ? [onlyDocument] : []);
  const [types, setTypes] = useState<string[]>([]);
  const [maxNodes, setMaxNodes] = useState(120);
  const [depth, setDepth] = useState(1);
  const [minConnections, setMinConnections] = useState(0);
  const [unconnected, setUnconnected] = useState(false);
  const [showDocuments, setShowDocuments] = useState(false);
  const [focus, setFocus] = useState<number | null>(null);
  const [detail, setDetail] = useState<EntityDetail | null>(null);
  const [graph, setGraph] = useState<UserGraph | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [version, setVersion] = useState(0); // bumped after a clean-up, to load again
  const [showMascot] = useShowMascot();

  const load = useCallback(async () => {
    void refreshKey; // a new key or version means: load again
    void version;
    setLoading(true);
    try {
      const [view, report] = await Promise.all([
        fromAnswer.length ? answerView(fromAnswer) : viewGraph({
          collectionId: typeof scope === "number" ? scope : undefined,
          unsorted: scope === "unsorted",
          documentIds: chosenDocuments,
          types,
          entityId: focus,
          depth,
          maxNodes,
          minConnections,
          includeDocuments: showDocuments,
          includeUnconnected: unconnected,
        }),
        graphHealth(),
      ]);
      setGraph(view);
      setHealth(report.overall);
      setError(null);
    } catch (problem) {
      // the entity in focus may be outside the chosen documents now
      if (problem instanceof ApiError && problem.status === 404 && focus !== null) {
        setFocus(null);
        setDetail(null);
      } else {
        setError(problem instanceof ApiError ? problem.message : "Could not load the graph.");
      }
    } finally {
      setLoading(false);
    }
  }, [scope, chosenDocuments, types, focus, depth, maxNodes, minConnections, showDocuments, unconnected, refreshKey, version, fromAnswer]);
  useLoad(load);

  function pick(entityId: number | null) {
    setFocus(entityId);
    if (entityId === null) return setDetail(null);
    getEntity(entityId).then(setDetail, () => setDetail(null));
  }

  async function cleanUp() {
    try {
      await deleteUnconnected();
      setVersion((v) => v + 1);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Could not delete them.");
    }
    setConfirming(false);
  }

  const nodes = useMemo(
    () => (graph?.entities ?? []).map((e) => ({ id: e.entity_id, name: e.name, type: e.entity_type, importance: e.importance })),
    [graph],
  );
  const edges = useMemo(
    () =>
      (graph?.relations ?? []).map((r) => ({
        id: r.relation_id,
        source: r.source_entity_id,
        target: r.target_entity_id,
        label: r.relation_type,
        linked: r.linked,
      })),
    [graph],
  );
  const documentNodes = useMemo(() => (graph?.documents ?? []).map((d) => ({ id: d.document_id, name: d.name })), [graph]);
  const mentions = useMemo(
    () => (graph?.mentions ?? []).map((m) => ({ document: m.document_id, entity: m.entity_id })),
    [graph],
  );

  // how many filters differ from their normal value
  const active =
    chosenDocuments.length +
    types.length +
    [maxNodes !== 120, depth !== 1, minConnections !== 0, unconnected, showDocuments].filter(Boolean).length;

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
  if (graph.total_entities === 0) {
    return (
      <div className="flex flex-col items-center gap-2 py-8 text-center">
        {showMascot ? <Mascot state={mascot} size={96} /> : <EmptyGraphArt className="h-24 w-auto" />}
        <p className="font-medium text-ink">No knowledge graph here yet</p>
        <p className="text-sm text-ink-muted">Upload a document and wait until its graph is ready.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <EntitySearch onPick={pick} />

      <details className="rounded-card border border-line bg-raised px-3">
        <summary className="min-h-10 cursor-pointer py-2 text-sm font-medium text-ink">
          Filters{active > 0 && ` (${active} on)`}
        </summary>
        <div className="space-y-4 pb-3">
          {documents.length > 1 && (
            <fieldset>
              <legend className="text-sm text-ink-muted">Documents (none chosen = all)</legend>
              <div className="mt-1 flex max-h-28 flex-wrap gap-2 overflow-y-auto">
                {documents.map((d) => (
                  <button
                    key={d.document_id}
                    type="button"
                    aria-pressed={chosenDocuments.includes(d.document_id)}
                    onClick={() => setChosenDocuments((list) => toggled(list, d.document_id))}
                    className={chipClass(chosenDocuments.includes(d.document_id))}
                  >
                    <span className="max-w-[14rem] truncate">{d.file_name}</span>
                  </button>
                ))}
              </div>
            </fieldset>
          )}

          <fieldset>
            <legend className="text-sm text-ink-muted">Entity types (none chosen = all)</legend>
            <div className="mt-1 flex flex-wrap gap-2">
              {TYPES.filter((t) => t !== "Other").map((type) => (
                <button
                  key={type}
                  type="button"
                  aria-pressed={types.includes(type)}
                  onClick={() => setTypes((list) => toggled(list, type))}
                  className={chipClass(types.includes(type))}
                >
                  <TypeMark type={type} />
                  {type}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="flex flex-wrap items-end gap-x-6 gap-y-3 text-sm text-ink-muted">
            <label className="block w-48">
              Most entities: {maxNodes}
              <input
                type="range"
                min={20}
                max={500}
                step={20}
                value={maxNodes}
                onChange={(event) => setMaxNodes(Number(event.target.value))}
                className="block min-h-10 w-full accent-accent"
              />
            </label>
            <label className="block">
              Depth around an entity
              <select
                value={depth}
                onChange={(event) => setDepth(Number(event.target.value))}
                className="mt-1 block min-h-10 rounded-control border border-line-strong bg-raised px-2 text-base text-ink"
              >
                {[1, 2, 3].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              At least this many connections
              <select
                value={minConnections}
                onChange={(event) => setMinConnections(Number(event.target.value))}
                className="mt-1 block min-h-10 rounded-control border border-line-strong bg-raised px-2 text-base text-ink"
              >
                {[0, 2, 3, 5, 10].map((n) => (
                  <option key={n} value={n}>
                    {n === 0 ? "any" : n}
                  </option>
                ))}
              </select>
            </label>
            <label className="inline-flex min-h-10 items-center gap-2">
              <input type="checkbox" checked={unconnected} onChange={(e) => setUnconnected(e.target.checked)} className="size-4 accent-accent" />
              Show unconnected
            </label>
            <label className="inline-flex min-h-10 items-center gap-2">
              <input type="checkbox" checked={showDocuments} onChange={(e) => setShowDocuments(e.target.checked)} className="size-4 accent-accent" />
              Show documents
            </label>
          </div>
        </div>
      </details>

      <div className="flex flex-wrap items-center gap-3">
        <p role="status" className="text-sm text-ink" data-testid="graph-count">
          {loading
            ? "Loading..."
            : graph.truncated
              ? `Showing ${graph.entities.length} of ${graph.matching_entities} entities (the most important)`
              : `Showing ${graph.entities.length} of ${graph.total_entities} entities`}
        </p>
        {fromAnswer.length > 0 && (
          <button type="button" onClick={onLeaveAnswer} className={buttonClass("secondary")}>
            Show the whole graph
          </button>
        )}
        {focus !== null && (
          <button type="button" onClick={() => pick(null)} className={buttonClass("secondary")}>
            Back to overview
          </button>
        )}
      </div>

      <div className="relative">
        <GraphCanvas
          nodes={nodes}
          edges={edges}
          documents={documentNodes}
          mentions={mentions}
          selected={focus}
          onSelect={pick}
          floatingLegend
          className="h-[34rem] max-h-[75dvh]"
        />
        {/* wide screens: the details float over the graph; narrow ones: they come under it */}
        {detail ? (
          <div className="mt-3 max-h-[75dvh] overflow-y-auto rounded-card lg:absolute lg:right-3 lg:top-3 lg:mt-0 lg:max-h-[calc(100%-5rem)] lg:w-72 lg:shadow-soft">
            <EntityCard detail={detail} onPick={pick} onAsk={onAsk} />
          </div>
        ) : (
          <p className="mt-2 text-sm text-ink-muted">
            Click an entity, or find one above, to see its neighbourhood and details. Each shape is a type, and dashed lines
            are guessed links.
          </p>
        )}
      </div>

      {health && health.unconnected > 0 && (
        <div className="text-sm">
          {confirming ? (
            <ConfirmBox
              title={health.unconnected === 1 ? "Delete 1 unconnected entity?" : `Delete ${health.unconnected} unconnected entities?`}
              detail="From all your documents. Only rebuilding a graph brings them back."
              onConfirm={() => void cleanUp()}
              onCancel={() => setConfirming(false)}
            />
          ) : (
            <p className="flex flex-wrap items-center gap-2 text-ink-muted">
              {health.unconnected === 1
                ? "1 entity in your knowledge base has no connection."
                : `${health.unconnected} entities in your knowledge base have no connection.`}
              <button type="button" onClick={() => setConfirming(true)} className={buttonClass("quiet")}>
                Delete
              </button>
            </p>
          )}
        </div>
      )}
    </div>
  );
}
