"use client";

// The steps of an answer made in Task mode. While the task runs it is a live timeline, one row
// per stage ("Search the web: 2 searches"). When finished it folds into one line:
// "Steps · 4 steps · 22 s · Small cloud + Web". Opening it shows each stage with its sources,
// retries and errors. After a reload the steps are fetched when it is opened.

import { useEffect, useState } from "react";

import { AlertIcon, CheckIcon, ChevronDownIcon, ChevronRightIcon, StopIcon } from "@/components/icons";
import { getTaskSteps, type AgentStep, type PlanItem, type TaskSummary } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import { formatSeconds, tierLabel } from "@/lib/format";

const STATUS_WORD: Record<AgentStep["status"], string> = {
  running: "Running",
  success: "Done",
  retried: "Done after a retry",
  failed: "Failed",
  cancelled: "Stopped",
};

function StatusIcon({ status }: { status: AgentStep["status"] }) {
  return (
    <span className={`task-icon task-icon-${status}`} title={STATUS_WORD[status]}>
      {status === "running" && <span aria-hidden="true" className="live-pulse inline-block size-2.5 rounded-full bg-live" />}
      {(status === "success" || status === "retried") && <CheckIcon className="size-4" />}
      {status === "failed" && <AlertIcon className="size-4" />}
      {status === "cancelled" && <StopIcon className="size-4" />}
      <span className="sr-only">{STATUS_WORD[status]}:</span>
    </span>
  );
}

// Steps of the same kind that follow each other are one stage (researchers and searches run
// side by side). The server counts stages the same way (agents/service.totals).
export function stagesOf(steps: AgentStep[]): AgentStep[][] {
  const stages: AgentStep[][] = [];
  for (const step of steps) {
    const last = stages[stages.length - 1];
    if (last && last[0].agent === step.agent) last.push(step);
    else stages.push([step]);
  }
  return stages;
}

function stageStatus(stage: AgentStep[]): AgentStep["status"] {
  for (const status of ["running", "failed", "cancelled", "retried"] as const) {
    if (stage.some((step) => step.status === status)) return status;
  }
  return "success";
}

function stageLabel(stage: AgentStep[], plan: PlanItem[]): string {
  const count = stage.length;
  switch (stage[0].agent) {
    case "planner":
      return plan.length === 0 ? "Planning" : `Plan: ${plan.length} ${plan.length === 1 ? "subtask" : "subtasks"}`;
    case "web_search":
      return `Search the web: ${count} ${count === 1 ? "search" : "searches"}`;
    case "researcher":
      return count === 1 ? "Research: 1 subtask" : `Research: ${count} subtasks in parallel`;
    case "reviewer":
      return "Check the findings";
    case "responder":
      return stage.some((step) => step.status === "running") ? "Writing the answer" : "Answer written";
  }
}

function StageRow({ stage, plan, details }: { stage: AgentStep[]; plan: PlanItem[]; details: boolean }) {
  const agent = stage[0].agent;
  const models = [...new Set(stage.map((step) => (step.tier ? tierLabel(step.tier) : "Tavily")))];
  const times = stage.map((step) => step.seconds).filter((s): s is number => s !== null);
  // searches and researchers run at the same time, so the longest one is the time of the stage
  const together = agent === "researcher" || agent === "web_search";
  const seconds = times.length === 0 ? null : together ? Math.max(...times) : times.reduce((a, b) => a + b, 0);

  return (
    <li className="task-step">
      <StatusIcon status={stageStatus(stage)} />
      <div className="min-w-0 flex-1">
        <p className="task-row">
          <span className="min-w-0 flex-1 break-words font-semibold text-ink">{stageLabel(stage, plan)}</span>
          {models.map((model) => (
            <span key={model} className="task-chip">
              {model}
            </span>
          ))}
          {seconds !== null && <span className="task-cost">{formatSeconds(seconds)}</span>}
        </p>
        {details && (
          <ul className="space-y-1 text-ink-muted">
            {agent === "planner" &&
              plan.map((item) => (
                <li key={item.number} className="break-words">
                  {item.number}. {item.title}
                </li>
              ))}
            {stage.map((step) => (
              <li key={step.position} className="break-words">
                {step.subtask_no !== null && <span className="text-ink">{step.subtask}. </span>}
                {/* the reviewer's remarks only matter when work was sent back */}
                {step.note && (agent !== "reviewer" || step.note.startsWith("Sent back")) && <span>{step.note} </span>}
                {step.retries > 0 && <span>Retried {step.retries}×. </span>}
                {step.error && <span className="text-danger">{step.error}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

function headline(summary: TaskSummary | null): string {
  if (!summary) return "Steps";
  const used = [...summary.tiers.map(tierLabel), ...(summary.web_searches > 0 ? ["Web"] : [])];
  return [
    "Steps",
    `${summary.steps} ${summary.steps === 1 ? "step" : "steps"}`,
    summary.seconds === null ? "" : formatSeconds(summary.seconds),
    used.join(" + "),
  ]
    .filter(Boolean)
    .join(" · ");
}

type Props = {
  chatId: number | null;
  messageId: number | null;
  plan: PlanItem[];
  steps: AgentStep[]; // empty after a reload: fetched here
  summary: TaskSummary | null; // set when the task has finished
  localOnly: boolean;
  open: boolean;
  onToggle: () => void;
};

export default function TaskSteps({ chatId, messageId, plan, steps, summary, localOnly, open, onToggle }: Props) {
  const [loaded, setLoaded] = useState<{ plan: PlanItem[]; steps: AgentStep[] } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const missing = steps.length === 0 && loaded === null;

  useEffect(() => {
    if (!open || !missing || chatId === null || messageId === null) return;
    let gone = false;
    getTaskSteps(chatId, messageId)
      .then((task) => !gone && setLoaded({ plan: task.plan, steps: task.step_list }))
      .catch((error: unknown) => !gone && setProblem(error instanceof ApiError ? error.message : "Could not load the steps."));
    return () => {
      gone = true;
    };
  }, [open, missing, chatId, messageId]);

  const shownPlan = plan.length > 0 ? plan : (loaded?.plan ?? []);
  const shownSteps = steps.length > 0 ? steps : (loaded?.steps ?? []);
  const finished = summary !== null;

  return (
    <section className="task-panel" data-testid="task-steps">
      <button type="button" aria-expanded={open} onClick={onToggle} className="task-toggle">
        {open ? <ChevronDownIcon className="size-4 shrink-0" /> : <ChevronRightIcon className="size-4 shrink-0" />}
        <span className="min-w-0 break-words">{headline(summary)}</span>
        {localOnly && <span className="task-chip">All steps on this computer</span>}
      </button>
      {open && (
        <div className="task-body">
          {problem && (
            <p role="alert" className="text-danger">
              {problem}
            </p>
          )}
          {shownSteps.length === 0 && !problem && <p className="text-ink-muted">Loading the steps...</p>}
          <ul className="task-list">
            {stagesOf(shownSteps).map((stage) => (
              <StageRow key={stage[0].position} stage={stage} plan={shownPlan} details={finished} />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
