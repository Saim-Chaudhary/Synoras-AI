// The knowledge base API: one function per backend endpoint (see backend/app/api/documents.py).

import { authFetch } from "@/lib/auth";

export type DocumentStatus = "Processing" | "Indexed" | "Failed";

export type GraphStatus = "Pending" | "Extracting" | "Ready" | "Failed";

export type DocumentGraph = {
  entities: { entity_id: number; name: string; entity_type: string; description: string }[];
  relations: { relation_id: number; source_entity_id: number; target_entity_id: number; relation_type: string }[];
};

export type KnowledgeDocument = {
  document_id: number;
  file_name: string;
  file_type: string;
  status: DocumentStatus;
  failure_reason: string | null;
  chunk_count: number; // pieces the file was cut into (0 until the text has been read)
  embedded_count: number; // pieces that are done: the progress
  graph_status: GraphStatus | null; // null = the knowledge graph was never started
  graph_error: string | null;
  extracted_count: number; // pieces the graph has read
  entity_count: number;
  relation_count: number;
  created_at: string;
};

export type SearchHit = {
  chunk_id: number;
  document_id: number;
  file_name: string;
  page_no: number | null;
  text: string;
  score: number;
};

export function listDocuments(): Promise<KnowledgeDocument[]> {
  return authFetch<KnowledgeDocument[]>("/documents");
}

export function uploadDocument(file: File): Promise<KnowledgeDocument> {
  const body = new FormData();
  body.append("file", file);
  return authFetch<KnowledgeDocument>("/documents", { method: "POST", body });
}

export function reindexDocument(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}/reindex`, { method: "POST" });
}

export function deleteDocument(documentId: number): Promise<void> {
  return authFetch<void>(`/documents/${documentId}`, { method: "DELETE" });
}

export function getDocumentGraph(documentId: number): Promise<DocumentGraph> {
  return authFetch<DocumentGraph>(`/documents/${documentId}/graph`);
}

// Builds the graph, or continues where it stopped.
export function buildDocumentGraph(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}/graph`, { method: "POST" });
}

export function searchDocuments(query: string): Promise<SearchHit[]> {
  return authFetch<SearchHit[]>("/dev/search", { method: "POST", body: { query } });
}
