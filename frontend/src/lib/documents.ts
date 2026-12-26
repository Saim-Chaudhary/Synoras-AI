// The knowledge base API: one function per backend endpoint (see backend/app/api/documents.py).

import { authFetch } from "@/lib/auth";

export type DocumentStatus = "Processing" | "Indexed" | "Failed";

export type GraphStatus = "Pending" | "Extracting" | "Ready" | "Failed";

export type KnowledgeDocument = {
  document_id: number;
  collection_id: number | null; // null = Unsorted
  file_name: string;
  file_type: string;
  status: DocumentStatus;
  failure_reason: string | null;
  chunk_count: number; // pieces the file was cut into (0 until the text has been read)
  embedded_count: number; // pieces that are done: the progress
  graph_status: GraphStatus | null; // null = the knowledge graph was never started
  graph_error: string | null;
  extracted_count: number; // pieces the graph has read
  rebuilding: boolean; // the old graph is in use while a new one is read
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

export function uploadDocument(file: File, collectionId: number | null = null): Promise<KnowledgeDocument> {
  const body = new FormData();
  body.append("file", file);
  if (collectionId !== null) body.append("collection_id", String(collectionId));
  return authFetch<KnowledgeDocument>("/documents", { method: "POST", body });
}

export function listProjectDocuments(projectId: number): Promise<KnowledgeDocument[]> {
  return authFetch<KnowledgeDocument[]>(`/projects/${projectId}/documents`);
}

export function uploadProjectDocument(projectId: number, file: File): Promise<KnowledgeDocument> {
  const body = new FormData();
  body.append("file", file);
  return authFetch<KnowledgeDocument>(`/projects/${projectId}/documents`, { method: "POST", body });
}

export function reindexDocument(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}/reindex`, { method: "POST" });
}

export function deleteDocument(documentId: number): Promise<void> {
  return authFetch<void>(`/documents/${documentId}`, { method: "DELETE" });
}

// Builds the graph, or continues where it stopped.
export function buildDocumentGraph(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}/graph`, { method: "POST" });
}

export function moveDocument(documentId: number, collectionId: number | null): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}`, { method: "PATCH", body: { collection_id: collectionId } });
}

export function rebuildDocumentGraph(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}/rebuild-graph`, { method: "POST" });
}

export function getDocument(documentId: number): Promise<KnowledgeDocument> {
  return authFetch<KnowledgeDocument>(`/documents/${documentId}`);
}

export type Passage = { chunk_id: number; file_name: string; page_no: number | null; text: string };

// The text behind one citation.
export function getPassage(chunkId: number): Promise<Passage> {
  return authFetch<Passage>(`/documents/chunks/${chunkId}`);
}

export function searchDocuments(query: string): Promise<SearchHit[]> {
  return authFetch<SearchHit[]>("/documents/search", { method: "POST", body: { query } });
}
