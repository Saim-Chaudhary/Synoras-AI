// The knowledge graph API (see backend/app/api/graph.py) and the shapes the panel draws.

import { authFetch } from "@/lib/auth";

export type GraphNode = {
  entity_id: number;
  name: string;
  entity_type: string;
  description: string;
  documents: string[]; // file names it comes from
};

export type GraphEdge = {
  relation_id: number;
  source_entity_id: number;
  target_entity_id: number;
  relation_type: string;
};

export type UserGraph = { entities: GraphNode[]; relations: GraphEdge[]; total_entities: number };

// What one answer touched, filled from the stream events while it is being written.
export type GraphTrace = {
  seeds: number[]; // entities found for the question
  entities: { entity_id: number; name: string; entity_type: string; hop: number }[];
  relations: { relation_id: number; source: number; target: number; label: string }[];
};

export function getGraph(limit: number): Promise<UserGraph> {
  return authFetch<UserGraph>(`/graph?limit=${limit}`);
}

export function getEntity(entityId: number): Promise<GraphNode> {
  return authFetch<GraphNode>(`/graph/entities/${entityId}`);
}
