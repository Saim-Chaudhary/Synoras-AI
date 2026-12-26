// The admin API (see backend/app/api/admin.py): accounts and system facts, never private data.

import { authFetch } from "@/lib/auth";

export type AdminUser = {
  user_id: number;
  name: string;
  email: string;
  role: string;
  status: string;
  created_at: string;
  last_login_at: string | null;
  chats: number;
  documents: number;
  memories: number;
  projects: number;
};

export type UserPage = { total: number; limit: number; offset: number; items: AdminUser[] };
export type ResetLink = { link: string; expires_at: string; emailed: boolean; email_problem: string | null };
export type AdminAction = { action_id: number; admin: string; target: string; action: string; created_at: string };
export type Job = { job_id: number; task_name: string; status: string; started_at: string; seconds: number | null; error: string | null };
export type ErrorEvent = { event_id: number; source: string; location: string; message: string; created_at: string };

export type SystemStatus = {
  worker_online: boolean;
  queue_length: number | null;
  database: boolean;
  redis: boolean;
  ollama: boolean;
  ollama_models: string[];
  groq_configured: boolean;
  openrouter_configured: boolean;
  tavily_configured: boolean;
  disk_free_bytes: number | null;
  disk_total_bytes: number | null;
  users_total: number;
  calls_today: number;
  cost_today: number;
  job_counts: Record<string, number>;
  jobs: Job[];
  errors: ErrorEvent[];
};

export const USERS_PER_PAGE = 25;

export function listUsers(search: string, offset: number): Promise<UserPage> {
  return authFetch<UserPage>(`/admin/users?q=${encodeURIComponent(search)}&limit=${USERS_PER_PAGE}&offset=${offset}`);
}

export function setUserActive(userId: number, active: boolean): Promise<void> {
  return authFetch<void>(`/admin/users/${userId}/${active ? "reactivate" : "deactivate"}`, { method: "POST" });
}

export function makeResetLink(userId: number): Promise<ResetLink> {
  return authFetch<ResetLink>(`/admin/users/${userId}/reset-link`, { method: "POST" });
}

export function listAdminActions(): Promise<AdminAction[]> {
  return authFetch<AdminAction[]>("/admin/actions");
}

export function getSystemStatus(): Promise<SystemStatus> {
  return authFetch<SystemStatus>("/admin/system");
}
