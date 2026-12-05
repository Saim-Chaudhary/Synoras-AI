"use client";

// Which documents a chat answers from: off (none), all, one collection, or chosen documents.
// Remembered for each chat in this browser. A chat that does not exist yet uses the key "new".

import { usePersistedString, readPersistedString, writePersistedString } from "@/lib/use-persisted";

export type Scope =
  | { mode: "off" }
  | { mode: "all" }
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

function parse(stored: string): Scope {
  try {
    const value = JSON.parse(stored) as Scope;
    if (value.mode === "all" || value.mode === "off") return { mode: value.mode };
    if (value.mode === "collection" && Number.isInteger(value.collectionId)) return value;
    if (value.mode === "documents" && Array.isArray(value.documentIds)) return value;
  } catch {
    // nothing stored, or something unreadable
  }
  return { mode: "off" };
}

export function readScope(chatId: number | null): Scope {
  return parse(readPersistedString(key(chatId), "") || oldChoice(chatId));
}

export function writeScope(chatId: number | null, scope: Scope): void {
  writePersistedString(key(chatId), JSON.stringify(scope));
}

export function useScope(chatId: number | null): [Scope, (scope: Scope) => void] {
  const [stored] = usePersistedString(key(chatId), "");
  // the server cannot know the stored value, so the first render is "off"
  return [stored ? parse(stored) : parse(typeof window === "undefined" ? "" : oldChoice(chatId)), (s) => writeScope(chatId, s)];
}

// The choice made before the chat existed now belongs to it, and the next new chat starts off.
export function moveScope(chatId: number): void {
  writeScope(chatId, readScope(null));
  writeScope(null, { mode: "off" });
}

// What the backend gets with a message (nothing when the knowledge base is off).
export function scopeBody(scope: Scope) {
  if (scope.mode === "off" || (scope.mode === "documents" && scope.documentIds.length === 0)) return undefined;
  if (scope.mode === "collection") return { mode: "collection" as const, collection_id: scope.collectionId };
  if (scope.mode === "documents") return { mode: "documents" as const, document_ids: scope.documentIds };
  return { mode: "all" as const };
}
