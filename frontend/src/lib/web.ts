// Web search and "Create project from this plan": see backend/app/api/web.py.

import { authFetch } from "@/lib/auth";

export type WebResult = { number: number; title: string; url: string; domain: string };

// What the web added to a reply. `queries` is exactly what was sent to the search service.
export type WebInfo = { queries: string[]; results: WebResult[]; searches: number; note: string | null };

export type PlanTask = { title: string; description: string };

// The project offered under a plan answer. project_id is set once it was created.
export type PlanInfo = { project_name: string; tasks: PlanTask[]; project_id: number | null };

export type WebSettings = { available: boolean; used_today: number; max_per_day: number };

export function getWebSettings(): Promise<WebSettings> {
  return authFetch<WebSettings>("/settings/web");
}

export function createProjectFromPlan(
  chatId: number,
  messageId: number,
  name: string,
  tasks: PlanTask[],
  moveChat: boolean,
): Promise<PlanInfo> {
  return authFetch<PlanInfo>(`/chats/${chatId}/messages/${messageId}/project`, {
    method: "POST",
    body: { name, tasks, move_chat: moveChat },
  });
}
