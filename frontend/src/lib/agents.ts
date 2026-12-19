// Task mode (the multi-agent reply): see backend/app/api/agents.py and agents/stream.py.

import { authFetch } from "@/lib/auth";

export type PlanItem = { number: number; title: string; question: string };

export type AgentStep = {
  position: number;
  agent: "planner" | "web_search" | "researcher" | "reviewer" | "responder";
  subtask_no: number | null;
  subtask: string;
  complexity: string;
  tier: string | null;
  model: string | null;
  seconds: number | null; // empty while the step runs
  cost: number | null;
  retries: number;
  status: "running" | "success" | "retried" | "failed" | "cancelled";
  note: string | null;
  error: string | null;
};

// The totals of one task, shown as the line under its answer.
export type TaskSummary = {
  run_id: number;
  status: "running" | "done" | "partial" | "failed" | "cancelled";
  reason: string | null;
  steps: number;
  tiers: string[];
  web_searches: number;
  seconds: number | null;
  estimated_cost_usd: number | null;
  model_calls: number;
  local_only: boolean;
};

export type TaskDetail = TaskSummary & { plan: PlanItem[]; step_list: AgentStep[] };

export type AgentSettings = { local_only: boolean; max_tasks_per_day: number; used_today: number };

export function getTaskSteps(chatId: number, messageId: number): Promise<TaskDetail> {
  return authFetch<TaskDetail>(`/chats/${chatId}/messages/${messageId}/steps`);
}

export function cancelTask(runId: number): Promise<void> {
  return authFetch<void>(`/agent-runs/${runId}/cancel`, { method: "POST" });
}

export function getAgentSettings(): Promise<AgentSettings> {
  return authFetch<AgentSettings>("/settings/agents");
}
