// The project tracking API: one function per backend endpoint (see backend/app/api/tracking.py).
// Suggestions come from reading the chats of a project; nothing changes until the person accepts.

import { authFetch } from "@/lib/auth";

export type SuggestionKind = "task_done" | "task_new" | "decision" | "tech" | "solution" | "note";
export type FactKind = "decision" | "tech" | "solution" | "note";

export type Tracking = {
  enabled: boolean;
  provider_set: boolean; // a model is set up for it in backend/.env
  pending_count: number;
  runs_today: number;
  runs_limit: number;
  paused: "daily_limit" | "provider_limit" | "last_run_failed" | null;
  paused_message: string | null;
};

export type Suggestion = {
  suggestion_id: number;
  chat_id: number | null;
  kind: SuggestionKind;
  payload: string;
  task_id: number | null;
  evidence: string;
  evidence_message_id: number | null;
  status: "pending" | "accepted" | "rejected";
  created_at: string;
  decided_at: string | null;
};

export type Fact = {
  fact_id: number;
  kind: FactKind;
  text: string;
  source_chat_id: number | null;
  edited: boolean;
  created_at: string;
};

export type ProjectState = {
  built: string[];
  left: string[];
  decisions: string[];
  tech: string[];
  method: "plain" | "model";
  generated_at: string | null;
  refreshing: boolean;
};

export const KIND_LABELS: Record<SuggestionKind, string> = {
  task_done: "Mark task done",
  task_new: "Add task",
  decision: "Decision",
  tech: "Tech",
  solution: "How it was solved",
  note: "Note",
};

const base = (projectId: number) => `/projects/${projectId}/tracking`;

export const getTracking = (projectId: number) => authFetch<Tracking>(base(projectId));

export const setTracking = (projectId: number, enabled: boolean) =>
  authFetch<Tracking>(base(projectId), { method: "PATCH", body: { enabled } });

export const listSuggestions = (projectId: number, offset = 0, limit = 20) =>
  authFetch<{ items: Suggestion[]; total: number }>(
    `${base(projectId)}/suggestions?status=pending&limit=${limit}&offset=${offset}`,
  );

export const acceptSuggestion = (projectId: number, suggestionId: number, text?: string) =>
  authFetch<Suggestion>(`${base(projectId)}/suggestions/${suggestionId}/accept`, {
    method: "POST",
    body: text === undefined ? undefined : { text },
  });

export const rejectSuggestion = (projectId: number, suggestionId: number) =>
  authFetch<Suggestion>(`${base(projectId)}/suggestions/${suggestionId}/reject`, { method: "POST" });

export const acceptAllSuggestions = (projectId: number) =>
  authFetch<{ accepted: number; failed: number }>(`${base(projectId)}/suggestions/accept-all`, { method: "POST" });

export const checkChat = (projectId: number, chatId: number) =>
  authFetch<{ status: "queued" }>(`${base(projectId)}/chats/${chatId}/check`, { method: "POST" });

export const listFacts = (projectId: number, offset = 0, limit = 100) =>
  authFetch<{ items: Fact[]; total: number }>(`${base(projectId)}/facts?limit=${limit}&offset=${offset}`);

export const updateFact = (projectId: number, factId: number, text: string) =>
  authFetch<Fact>(`${base(projectId)}/facts/${factId}`, { method: "PATCH", body: { text } });

export const deleteFact = (projectId: number, factId: number) =>
  authFetch<void>(`${base(projectId)}/facts/${factId}`, { method: "DELETE" });

export const getState = (projectId: number) => authFetch<ProjectState>(`${base(projectId)}/state`);

export const refreshState = (projectId: number) =>
  authFetch<ProjectState>(`${base(projectId)}/state/refresh`, { method: "POST" });
