// The routing and cost log (see backend/app/api/routing_log.py).

import { authFetch } from "@/lib/auth";
import { downloadFile } from "@/lib/download";

export type LogSource = "reply" | "task_step" | "web_search";

export type LogRow = {
  source: LogSource;
  row_id: number;
  time: string;
  chat_id: number;
  chat_title: string;
  project_id: number | null;
  message_id: number | null;
  kind: string;
  description: string;
  complexity: string | null;
  tier: string | null;
  model: string | null;
  seconds: number;
  cost: number | null;
  baseline_cost: number | null;
  tokens_in: number | null;
  tokens_out: number | null;
  estimated: boolean;
  fallback: boolean;
  status: string | null;
  note: string | null;
  credits: number | null;
};

export type LogPage = { total: number; limit: number; offset: number; items: LogRow[] };
export type Bucket = { key: string; calls: number; cost: number };

export type LogSummary = {
  calls: number;
  model_calls: number;
  web_searches: number;
  web_credits: number;
  total_cost: number;
  average_seconds: number | null;
  baseline_cost: number;
  compared_cost: number;
  saving: number;
  saving_percent: number | null;
  estimated_rows: number;
  strongest_model: string | null;
  by_complexity: Bucket[];
  by_model: Bucket[];
  per_day: Bucket[];
};

export type LogFilters = {
  chat_id?: number;
  project_id?: number;
  from?: string; // YYYY-MM-DD, the person's own day
  to?: string;
  complexity?: string;
  model?: string;
  source?: string;
};

export type LogSort = "time" | "cost" | "duration";

export const PAGE_SIZE = 25;

function query(filters: LogFilters, extra: Record<string, string | number> = {}): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...filters, ...extra })) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  params.set("tz_offset", String(new Date().getTimezoneOffset()));
  return `?${params.toString()}`;
}

export function getLog(filters: LogFilters, sort: LogSort, order: "asc" | "desc", offset: number): Promise<LogPage> {
  return authFetch<LogPage>(`/routing/log${query(filters, { sort, order, offset, limit: PAGE_SIZE })}`);
}

export function getLogSummary(filters: LogFilters): Promise<LogSummary> {
  return authFetch<LogSummary>(`/routing/summary${query(filters)}`);
}

export function getLogModels(): Promise<string[]> {
  return authFetch<string[]>("/routing/models");
}

export function downloadLogCsv(filters: LogFilters): Promise<void> {
  return downloadFile(`/routing/log.csv${query(filters)}`, "routing-log.csv");
}
