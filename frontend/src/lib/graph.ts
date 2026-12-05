// The knowledge graph API (see backend/app/api/graph.py) and the shapes the screens draw.

import { authFetch } from "@/lib/auth";

export type GraphNode = {
  entity_id: number;
  name: string;
  entity_type: string;
  description: string;
  importance: number;
  documents: string[]; // file names it comes from
};

export type GraphEdge = {
  relation_id: number;
  source_entity_id: number;
  target_entity_id: number;
  relation_type: string;
  linked: boolean; // guessed across pieces
};

export type UserGraph = {
  entities: GraphNode[];
  relations: GraphEdge[];
  total_entities: number;
  total_relations: number;
  matching_entities: number;
  truncated: boolean;
  max_nodes: number;
  documents: { document_id: number; name: string }[];
  mentions: { document_id: number; entity_id: number; count: number }[];
};

export type EntityDetail = GraphNode & {
  mentions: { document_id: number; file_name: string; count: number }[];
  connections: {
    entity_id: number;
    name: string;
    relation_type: string;
    direction: "in" | "out";
    linked: boolean;
  }[];
  sources: { chunk_id: number; file_name: string; page_no: number | null; text: string }[];
};

export type EntityMatch = { entity_id: number; name: string; entity_type: string };

export type Health = {
  entities: number;
  relations: number;
  unconnected: number;
  suspected_duplicates: number | null;
  last_built: string | null;
};

export type HealthReport = {
  overall: Health;
  documents: (Health & { document_id: number })[];
};

export type ViewQuery = {
  collectionId?: number;
  unsorted?: boolean;
  documentIds?: number[];
  types?: string[];
  entityId?: number | null;
  depth?: number;
  maxNodes?: number;
  minConnections?: number;
  includeDocuments?: boolean;
  includeUnconnected?: boolean;
};

// What one answer touched, filled from the stream events while it is being written.
export type GraphTrace = {
  seeds: number[]; // entities found for the question
  entities: { entity_id: number; name: string; entity_type: string; hop: number }[];
  relations: { relation_id: number; source: number; target: number; label: string }[];
};

export function viewGraph(query: ViewQuery): Promise<UserGraph> {
  const params = new URLSearchParams();
  if (query.collectionId !== undefined) params.set("collection_id", String(query.collectionId));
  if (query.unsorted) params.set("unsorted", "true");
  for (const id of query.documentIds ?? []) params.append("document_id", String(id));
  for (const type of query.types ?? []) params.append("entity_type", type);
  if (query.entityId) params.set("entity_id", String(query.entityId));
  if (query.depth) params.set("depth", String(query.depth));
  if (query.maxNodes) params.set("max_nodes", String(query.maxNodes));
  if (query.minConnections) params.set("min_connections", String(query.minConnections));
  if (query.includeDocuments) params.set("include_documents", "true");
  if (query.includeUnconnected) params.set("include_unconnected", "true");
  return authFetch<UserGraph>(`/graph?${params}`);
}

export function getGraph(limit: number): Promise<UserGraph> {
  return viewGraph({ maxNodes: limit });
}

export function getEntity(entityId: number): Promise<EntityDetail> {
  return authFetch<EntityDetail>(`/graph/entities/${entityId}`);
}

export function searchEntities(query: string): Promise<EntityMatch[]> {
  return authFetch<EntityMatch[]>(`/graph/search?q=${encodeURIComponent(query)}`);
}

// Without the duplicate search, which is slow on a large graph.
export function graphHealth(): Promise<HealthReport> {
  return authFetch<HealthReport>("/graph/health?duplicates=false");
}

export function deleteUnconnected(): Promise<{ removed: number }> {
  return authFetch<{ removed: number }>("/graph/unconnected", { method: "DELETE" });
}

// ---------- one chat answer ----------

export type FocusGraph = {
  entities: GraphNode[];
  relations: GraphEdge[];
  used_entity_ids: number[]; // the others only connect them
  truncated: boolean;
};

export function answerGraph(messageId: number): Promise<FocusGraph> {
  return authFetch<FocusGraph>(`/graph/answers/${messageId}`);
}

export function focusGraph(entityIds: number[]): Promise<FocusGraph> {
  return authFetch<FocusGraph>("/graph/focus", { method: "POST", body: { entity_ids: entityIds } });
}

// "Open in Knowledge Base": the entities are handed to the next page, once.
const FOCUS_KEY = "synoras_graph_focus";

export function setGraphFocus(entityIds: number[]): void {
  try {
    window.sessionStorage.setItem(FOCUS_KEY, JSON.stringify(entityIds));
  } catch {
    // storage blocked: the Knowledge Base opens normally
  }
}

export function takeGraphFocus(): number[] {
  try {
    const stored = window.sessionStorage.getItem(FOCUS_KEY);
    window.sessionStorage.removeItem(FOCUS_KEY);
    const ids: unknown = stored ? JSON.parse(stored) : [];
    return Array.isArray(ids) ? ids.filter((id): id is number => Number.isInteger(id)) : [];
  } catch {
    return [];
  }
}
