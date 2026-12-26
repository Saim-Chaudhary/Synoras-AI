// The chat API: one function per backend endpoint (see backend/app/api/chats.py).
// Every call needs a login, so they all go through authFetch.

import type { TaskSummary } from "@/lib/agents";
import { authFetch } from "@/lib/auth";
import type { UsedMemory } from "@/lib/memories";
import type { PlanInfo, WebInfo } from "@/lib/web";

export type ChatSummary = {
  chat_id: number;
  project_id: number | null; // empty for a personal chat
  title: string;
  pinned: boolean;
  created_at: string;
  updated_at: string;
};

// How a reply was routed. It is shown as the small note under each reply.
export type Routing = {
  complexity: string;
  tier: string;
  model: string;
  seconds: number;
  estimated_cost_usd: number | null;
  note: string | null;
};

// What a reply from the knowledge base used.
export type ReplySource = {
  number: number; // the [n] in the answer
  document_id: number;
  chunk_id: number | null;
  file_name: string;
  page_no: number | null;
  cited: boolean;
};

export type Retrieval = {
  mode: "graph" | "similarity" | "none";
  entity_count: number;
  relation_count: number;
  sources: ReplySource[];
};

export type ServerMessage = {
  message_id: number;
  sender: "user" | "assistant";
  text: string;
  model_used: string | null;
  created_at: string;
  routing: Routing | null;
  retrieval: Retrieval | null;
  memories_used?: UsedMemory[]; // the memories the model was given for this reply
  task?: TaskSummary | null; // only for answers made in Task mode
  web?: WebInfo | null; // only for answers that searched the web
  plan?: PlanInfo | null; // only for plan answers
};

// The project a chat belongs to (shown in the chat's header).
export type ProjectRef = { project_id: number; title: string };

export type ChatDetail = ChatSummary & { project: ProjectRef | null; messages: ServerMessage[] };

export function listChats(query?: string): Promise<ChatSummary[]> {
  const search = query?.trim();
  return authFetch<ChatSummary[]>(search ? `/chats?q=${encodeURIComponent(search)}` : "/chats");
}

// Project chats too (the sidebar list leaves them out).
export function listAllChats(): Promise<ChatSummary[]> {
  return authFetch<ChatSummary[]>("/chats?scope=all");
}

export function createChat(): Promise<ChatSummary> {
  return authFetch<ChatSummary>("/chats", { method: "POST" });
}

export function getChat(chatId: number): Promise<ChatDetail> {
  return authFetch<ChatDetail>(`/chats/${chatId}`);
}

export function renameChat(chatId: number, title: string): Promise<ChatSummary> {
  return authFetch<ChatSummary>(`/chats/${chatId}`, { method: "PATCH", body: { title } });
}

export function pinChat(chatId: number, pinned: boolean): Promise<ChatSummary> {
  return authFetch<ChatSummary>(`/chats/${chatId}`, { method: "PATCH", body: { pinned } });
}

export function deleteChat(chatId: number): Promise<void> {
  return authFetch<void>(`/chats/${chatId}`, { method: "DELETE" });
}
