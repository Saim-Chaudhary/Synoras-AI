"use client";

// Which documents a chat answers from: off (none), all, one collection, or chosen documents.
// Remembered for each chat in this browser. A chat that does not exist yet uses the key "new".

import { usePersistedString, readPersistedString, writePersistedString } from "@/lib/use-persisted";

export type Scope =
  | { mode: "off" }
  | { mode: "all" }
  | { mode: "project" } // the documents of the chat's project (the default in a project chat)
  | { mode: "collection"; collectionId: number }
  | { mode: "documents"; documentIds: number[] };

function key(chatId: number | null): string {
  return `synoras_scope_${chatId ?? "new"}`;
}

// Before the scope menu there was one tick box, saved under this key.
function oldChoice(chatId: number | null): string {
  try {
    return window.localStorage.getItem(`synoras_kb_${chatId ?? "new"}`) === "1" ? '{"mode":"all"}' : "";
  } catch {
    return "";
  }
}

// Nothing stored means: the project's documents in a project chat, no documents elsewhere.
function parse(stored: string, inProject: boolean): Scope {
  const fallback: Scope = inProject ? { mode: "project" } : { mode: "off" };
  try {
    const value = JSON.parse(stored) as Scope;
    if (value.mode === "all" || value.mode === "off") return { mode: value.mode };
    if (value.mode === "project") return fallback; // "project" means nothing in a personal chat
    if (value.mode === "collection" && Number.isInteger(value.collectionId)) return value;
    if (value.mode === "documents" && Array.isArray(value.documentIds)) return value;
  } catch {
    // nothing stored, or something unreadable
  }
  return fallback;
}

function stored(chatId: number | null): string {
  return readPersistedString(key(chatId), "") || oldChoice(chatId);
}

export function readScope(chatId: number | null, inProject = false): Scope {
  return parse(stored(chatId), inProject);
}

export function writeScope(chatId: number | null, scope: Scope): void {
  writePersistedString(key(chatId), JSON.stringify(scope));
}

export function useScope(chatId: number | null, inProject: boolean): [Scope, (scope: Scope) => void] {
  const [saved] = usePersistedString(key(chatId), "");
  // the server cannot know the stored value, so it draws the default
  const value = saved || (typeof window === "undefined" ? "" : oldChoice(chatId));
  return [parse(value, inProject), (scope) => writeScope(chatId, scope)];
}

// The choice made before the chat existed now belongs to it, and the next new chat starts fresh.
export function moveScope(chatId: number): void {
  const chosen = stored(null);
  if (chosen) writePersistedString(key(chatId), chosen);
  writePersistedString(key(null), "");
  try {
    window.localStorage.removeItem("synoras_kb_new");
  } catch {
    // storage is not available: nothing to clear
  }
}

// What the backend gets with a message (nothing when the knowledge base is off).
export function scopeBody(scope: Scope) {
  if (scope.mode === "off" || (scope.mode === "documents" && scope.documentIds.length === 0)) return undefined;
  if (scope.mode === "collection") return { mode: "collection" as const, collection_id: scope.collectionId };
  if (scope.mode === "documents") return { mode: "documents" as const, document_ids: scope.documentIds };
  return { mode: scope.mode };
}
