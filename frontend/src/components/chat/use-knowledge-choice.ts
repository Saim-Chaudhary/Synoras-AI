"use client";

// "Use knowledge base": off by default and remembered for each chat (in this browser).
// A chat that does not exist yet uses the key "new"; its choice moves to the chat when created.

import { readPersistedBoolean, usePersistedBoolean, writePersistedBoolean } from "@/lib/use-persisted";

function key(chatId: number | null): string {
  return `synoras_kb_${chatId ?? "new"}`;
}

export function useKnowledgeChoice(chatId: number | null): [boolean, (value: boolean) => void] {
  return usePersistedBoolean(key(chatId), false);
}

// For code outside React rendering (the send functions).
export function readKnowledgeChoice(chatId: number | null): boolean {
  return readPersistedBoolean(key(chatId), false);
}

// The choice made before the chat existed now belongs to it, and the next new chat starts off.
export function moveKnowledgeChoice(chatId: number): void {
  writePersistedBoolean(key(chatId), readKnowledgeChoice(null));
  writePersistedBoolean(key(null), false);
}
