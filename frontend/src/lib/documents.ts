// The knowledge base API: one function per backend endpoint (see backend/app/api/documents.py).

import { authFetch } from "@/lib/auth";

export type DocumentStatus = "Processing" | "Indexed" | "Failed";

export type KnowledgeDocument = {
  document_id: number;
  file_name: string;
  file_type: string;
  status: DocumentStatus;
  failure_reason: string | null;
  chunk_count: number; // pieces the file was cut into (0 until the text has been read)
  embedded_count: number; // pieces that are done: the progress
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

export function searchDocuments(query: string): Promise<SearchHit[]> {
  return authFetch<SearchHit[]>("/dev/search", { method: "POST", body: { query } });
}
