"use client";

// The list of calls. A wide table from 768 px; below that the same rows as stacked blocks, so
// nothing has to be scrolled sideways on a phone. A row opens to show its details, and a Task-mode
// row shows all the steps of its task.

import Link from "next/link";
import { useState } from "react";

import { authFetch } from "@/lib/auth";
import { formatCost, formatDateTime, formatSeconds, tierLabel } from "@/lib/format";
import type { LogRow, LogSort } from "@/lib/routing-log";

type Step = { position: number; agent: string; subtask: string; tier: string | null; seconds: number; cost: number | null; status: string };

const KIND: Record<string, string> = {
  reply: "Reply",
  title: "Chat title",
  search_query: "Search query",
  report: "Report summary",
  planner: "Task: planner",
  researcher: "Task: researcher",
  reviewer: "Task: reviewer",
  responder: "Task: answer",
  web_search: "Web search",
};

function Badge({ children, live = false }: { children: string; live?: boolean }) {
  return (
    <span className={`rounded-full border px-2 py-0.5 text-xs ${live ? "border-live bg-live-soft text-ink" : "border-line text-ink-muted"}`}>
      {children}
    </span>
  );
}

function Details({ row }: { row: LogRow }) {
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function loadSteps() {
    try {
      const task = await authFetch<{ step_list: Step[] }>(`/chats/${row.chat_id}/messages/${row.message_id}/task`);
      setSteps(task.step_list);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Could not load the steps.");
    }
  }

  const facts: [string, string][] = [
    ["Request", row.description],
    ["Tokens in / out", row.tokens_in === null ? "none" : `${row.tokens_in} / ${row.tokens_out}${row.estimated ? " (estimated)" : ""}`],
    ["On the strongest model", row.baseline_cost === null ? "not compared" : formatCost(row.baseline_cost)],
  ];
  if (row.credits !== null) facts.push(["Credits", String(row.credits)]);
  if (row.status) facts.push(["Status", row.status]);
  if (row.note) facts.push(["Note", row.note]);

  return (
    <div className="space-y-2 rounded-card bg-surface p-3 text-sm">
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
        {facts.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="text-ink-muted">{name}</dt>
            <dd className="break-words text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      {row.source === "task_step" && row.message_id !== null && (
        <>
          {steps === null ? (
            <button type="button" onClick={() => void loadSteps()} className="min-h-10 font-semibold text-accent underline">
              Show all steps of this task
            </button>
          ) : (
            <ol className="space-y-1">
              {steps.map((step) => (
                <li key={step.position} className="break-words text-ink">
                  {step.position}. {step.agent}: {step.subtask}
                  <span className="text-ink-muted">
                    {" "}
                    ({step.tier ? tierLabel(step.tier) : "no model"}, {formatSeconds(step.seconds)}, {step.status})
                  </span>
                </li>
              ))}
            </ol>
          )}
          {problem && <p role="alert" className="text-danger">{problem}</p>}
        </>
      )}
    </div>
  );
}

type Props = {
  rows: LogRow[];
  sort: LogSort;
  order: "asc" | "desc";
  onSort: (sort: LogSort) => void;
};

export default function LogTable({ rows, sort, order, onSort }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const keyOf = (row: LogRow) => `${row.source}-${row.row_id}`;
  const toggle = (row: LogRow) => setOpen(open === keyOf(row) ? null : keyOf(row));

  const sortButton = (name: LogSort, label: string) => (
    <button type="button" onClick={() => onSort(name)} className="min-h-10 rounded-control font-medium hover:text-ink">
      {label}
      <span aria-hidden="true">{sort === name ? (order === "desc" ? " ↓" : " ↑") : ""}</span>
    </button>
  );
  const sorted = (name: LogSort) => (sort === name ? (order === "desc" ? "descending" : "ascending") : "none");

  const chatLink = (row: LogRow) => (
    <Link href={`/chat/${row.chat_id}`} className="inline-flex min-h-10 min-w-0 max-w-full items-center text-accent underline">
      <span className="truncate">{row.chat_title}</span>
    </Link>
  );
  const detailsButton = (row: LogRow) => (
    <button
      type="button"
      aria-expanded={open === keyOf(row)}
      aria-label={`Details of ${KIND[row.kind] ?? row.kind} from ${formatDateTime(row.time)}`}
      onClick={() => toggle(row)}
      className="min-h-10 rounded-control px-3 text-sm font-semibold text-ink-muted hover:bg-surface-hover hover:text-ink"
    >
      {open === keyOf(row) ? "Hide" : "Details"}
    </button>
  );
  const badges = (row: LogRow) => (
    <span className="flex flex-wrap gap-1">
      {row.fallback && <Badge live>Fallback</Badge>}
      {row.estimated && <Badge>Estimated</Badge>}
      {row.status === "failed" && <Badge live>Failed</Badge>}
    </span>
  );

  return (
    <>
      {/* phones: stacked rows, with their own sort buttons */}
      <div className="md:hidden">
        <p className="flex flex-wrap items-center gap-3 text-sm text-ink-muted">
          Sort by {sortButton("time", "time")} {sortButton("cost", "cost")} {sortButton("duration", "duration")}
        </p>
        <ul className="border-t border-line">
          {rows.map((row) => (
            <li key={keyOf(row)} className="border-b border-line py-3 text-sm">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-ink">{KIND[row.kind] ?? row.kind}</p>
                  <p className="text-ink-muted">{formatDateTime(row.time)}</p>
                </div>
                {detailsButton(row)}
              </div>
              {chatLink(row)}
              <p className="break-all text-ink-muted">
                {row.model ?? "no model"} · {formatSeconds(row.seconds)} · {formatCost(row.cost)}
                {row.complexity ? ` · ${row.complexity}` : ""}
              </p>
              {badges(row)}
              {open === keyOf(row) && <Details row={row} />}
            </li>
          ))}
        </ul>
      </div>

      <div className="hidden overflow-x-auto md:block">
        <table className="w-full min-w-[44rem] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-ink-muted">
              <th scope="col" aria-sort={sorted("time")} className="py-1 pr-3">{sortButton("time", "Time")}</th>
              <th scope="col" className="py-1 pr-3 font-medium">Call</th>
              <th scope="col" className="py-1 pr-3 font-medium">Model</th>
              <th scope="col" aria-sort={sorted("duration")} className="py-1 pr-3 text-right">{sortButton("duration", "Duration")}</th>
              <th scope="col" aria-sort={sorted("cost")} className="py-1 pr-3 text-right">{sortButton("cost", "Cost")}</th>
              <th scope="col" className="py-1"><span className="sr-only">Details</span></th>
            </tr>
          </thead>
          {rows.map((row) => (
            <tbody key={keyOf(row)} className="border-b border-line">
              <tr className="align-top">
                <td className="whitespace-nowrap py-2 pr-3 text-ink-muted">{formatDateTime(row.time)}</td>
                <td className="max-w-[16rem] py-2 pr-3">
                  <p className="text-ink">{KIND[row.kind] ?? row.kind}</p>
                  {chatLink(row)}
                  {badges(row)}
                </td>
                <td className="max-w-[14rem] break-all py-2 pr-3">
                  <p className="text-ink">{row.model ?? "no model"}</p>
                  <p className="text-ink-muted">
                    {row.tier ? tierLabel(row.tier) : ""}
                    {row.tier && row.complexity ? " · " : ""}
                    {row.complexity ?? ""}
                  </p>
                </td>
                <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums text-ink">{formatSeconds(row.seconds)}</td>
                <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums text-ink">{formatCost(row.cost)}</td>
                <td className="py-1 text-right">{detailsButton(row)}</td>
              </tr>
              {open === keyOf(row) && (
                <tr>
                  <td colSpan={6} className="pb-3">
                    <Details row={row} />
                  </td>
                </tr>
              )}
            </tbody>
          ))}
        </table>
      </div>
    </>
  );
}
