// The memory API: one function per backend endpoint (see backend/app/api/memories.py), and the
// plain words the screens use for types, freshness and history.

import { authFetch } from "@/lib/auth";

export type MemoryType = "stable" | "slow" | "fast";
export type MemoryStatus = "active" | "needs_check" | "archived";

export type Memory = {
  memory_id: number;
  text: string;
  type: MemoryType;
  category: string;
  status: MemoryStatus;
  confidence: number; // 0 to 1
  days_until_check: number | null; // 0 = needs a check now; null = archived
  last_confirmed_at: string;
  created_at: string;
  updated_at: string;
  source_chat_id: number | null;
  source_message_id: number | null;
};

export type MemoryVersion = {
  version_id: number;
  memory_id: number;
  text: string;
  type: MemoryType;
  changed_at: string;
  reason: "created" | "edited" | "confirmed" | "conflict_resolved" | "restored";
};

export type Resolution = "keep_old" | "use_new" | "keep_both";

export type MemoryConflict = {
  conflict_id: number;
  existing_memory_id: number;
  existing_text: string;
  new_text: string;
  new_type: MemoryType;
  new_category: string;
  status: "pending" | "resolved";
  resolution: Resolution | null;
  created_at: string;
  resolved_at: string | null;
};

// A memory that was given to the model for one reply.
export type UsedMemory = { memory_id: number; text: string };

// What the background job made from one user message (empty while it is not finished).
export type MemoryActivity = {
  saved: { memory_id: number; text: string }[];
  conflicts: { conflict_id: number; existing_memory_id: number; new_text: string }[];
};

export type MemorySummary = { active: number; needs_check: number; archived: number; pending_conflicts: number };

export type MemorySort = "newest" | "oldest" | "attention";

export type MemoryFilters = {
  status?: MemoryStatus;
  type?: MemoryType;
  search?: string;
  category?: string;
};

export type CategoryCount = { category: string; count: number };

// The paragraph "What Synoras knows about you". text is only there in the state "ready".
export type SummaryText = {
  state: "off" | "too_few" | "unavailable" | "ready" | "updating" | "waiting";
  text: string | null;
  generated_at: string | null;
  memory_count: number;
  newer: boolean; // memories were added since it was written
};

function query(values: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

export const listMemories = (values: MemoryFilters & { sort?: MemorySort; limit?: number; offset?: number } = {}) =>
  authFetch<Memory[]>(`/memories${query(values)}`);
export const listCategories = (values: Omit<MemoryFilters, "category"> = {}) =>
  authFetch<CategoryCount[]>(`/memories/categories${query(values)}`);
export const getMemory = (id: number) => authFetch<Memory>(`/memories/${id}`);
export const bulkMemories = (ids: number[], action: "archive" | "delete") =>
  authFetch<{ done: number }>("/memories/bulk", { method: "POST", body: { ids, action } });

export const getSummaryText = () => authFetch<SummaryText>("/memories/summary-text");
export const refreshSummaryText = () => authFetch<SummaryText>("/memories/summary-text/refresh", { method: "POST" });
export const memorySummary = () => authFetch<MemorySummary>("/memories/summary");

export const addMemory = (body: { text: string; type: MemoryType; category: string }) =>
  authFetch<Memory>("/memories", { method: "POST", body });

export const updateMemory = (
  id: number,
  body: { text?: string; type?: MemoryType; category?: string; status?: "active" | "archived" },
) => authFetch<Memory>(`/memories/${id}`, { method: "PATCH", body });

export const confirmMemory = (id: number) => authFetch<Memory>(`/memories/${id}/confirm`, { method: "POST" });
export const deleteMemory = (id: number) => authFetch<void>(`/memories/${id}`, { method: "DELETE" });
export const deleteAllMemories = () =>
  authFetch<{ deleted: number }>("/memories", { method: "DELETE", body: { confirm: true } });

export const memoryVersions = (id: number) => authFetch<MemoryVersion[]>(`/memories/${id}/versions`);
export const restoreMemory = (id: number, versionId: number) =>
  authFetch<Memory>(`/memories/${id}/restore/${versionId}`, { method: "POST" });

export const listConflicts = () => authFetch<MemoryConflict[]>("/memories/conflicts");
export const resolveConflict = (id: number, resolution: Resolution) =>
  authFetch<MemoryConflict>(`/memories/conflicts/${id}/resolve`, { method: "POST", body: { resolution } });

export const recheckMemories = (chatId: number) => authFetch<Memory[]>(`/memories/recheck?chat_id=${chatId}`);
export const memoryActivity = (chatId: number, messageId: number) =>
  authFetch<MemoryActivity>(`/memories/activity?chat_id=${chatId}&message_id=${messageId}`);

export const getMemorySetting = () => authFetch<{ memory_enabled: boolean }>("/settings/memory");
export const setMemorySetting = (enabled: boolean) =>
  authFetch<{ memory_enabled: boolean }>("/settings/memory", { method: "PATCH", body: { enabled } });

// ---------- plain words ----------

export const TYPES: { value: MemoryType; label: string; description: string }[] = [
  { value: "stable", label: "Long-lasting", description: "Hardly ever changes, for example your name or where you were born." },
  { value: "slow", label: "Medium", description: "Changes now and then, for example your job, your city or what you like." },
  { value: "fast", label: "Short-term", description: "True for days or weeks, for example a plan for this week or an exam." },
];

export function typeLabel(type: MemoryType): string {
  return TYPES.find((t) => t.value === type)?.label ?? type;
}

// "Check in 40 days", "Check in about 5 months", or "Needs a check".
export function freshnessText(memory: Memory): string {
  if (memory.status === "archived") return "Archived: not used and not checked";
  const days = memory.days_until_check ?? 0;
  if (memory.status === "needs_check" || days <= 0) return "Needs a check";
  if (days < 90) {
    const whole = Math.max(1, Math.ceil(days));
    return `Check in ${whole} ${whole === 1 ? "day" : "days"}`;
  }
  const months = Math.round(days / 30);
  if (months < 36) return `Check in about ${months} months`;
  return `Check in about ${Math.round(months / 12)} years`;
}

export function percent(memory: Memory): number {
  return Math.round(memory.confidence * 100);
}

export const REASON_TEXT: Record<MemoryVersion["reason"], string> = {
  created: "Created",
  edited: "Edited",
  confirmed: "Confirmed as still true",
  conflict_resolved: "Replaced after a conflict",
  restored: "Restored from an older version",
};

export const RESOLUTION_TEXT: Record<Resolution, string> = {
  keep_old: "Kept the old memory. The new statement was ignored.",
  use_new: "Now using the new statement. The old text is kept in the history.",
  keep_both: "Kept both as separate memories.",
};
