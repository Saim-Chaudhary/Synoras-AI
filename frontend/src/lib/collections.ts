// Collections: groups of documents (see backend/app/api/collections.py).

import { authFetch } from "@/lib/auth";

export type CollectionSummary = {
  collection_id: number;
  name: string;
  description: string;
  document_count: number;
};

export type CollectionList = {
  collections: CollectionSummary[];
  unsorted: { document_count: number };
  total_documents: number;
  max_documents: number;
  max_per_collection: number;
  max_upload_mb: number;
};

export function listCollections(): Promise<CollectionList> {
  return authFetch<CollectionList>("/collections");
}

export function createCollection(name: string): Promise<unknown> {
  return authFetch("/collections", { method: "POST", body: { name } });
}

export function renameCollection(collectionId: number, name: string): Promise<unknown> {
  return authFetch(`/collections/${collectionId}`, { method: "PATCH", body: { name } });
}

export function deleteCollection(collectionId: number, documents: "keep" | "delete"): Promise<void> {
  return authFetch<void>(`/collections/${collectionId}?documents=${documents}`, { method: "DELETE" });
}
