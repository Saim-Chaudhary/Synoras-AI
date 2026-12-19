"use client";

// The "Steps" panel above an answer made in Task mode: the plan, then one row per agent step.
// While the task runs the steps come from the stream; after a reload they are fetched when the
// panel is opened.

import { useEffect, useState } from "react";

import { AlertIcon, CheckIcon, ChevronDownIcon, ChevronRightIcon, StopIcon } from "@/components/icons";
import { getTaskSteps, type AgentStep, type PlanItem } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import { formatCost, formatSeconds, tierLabel } from "@/lib/format";

const ROLE: Record<AgentStep["agent"], string> = {
  planner: "Planner",
  researcher: "Researcher",
  reviewer: "Reviewer",
  responder: "Responder",
};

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

function StepRow({ step }: { step: AgentStep }) {
  return (
    <li className="task-step">
      <StatusIcon status={step.status} />
      <div className="min-w-0 flex-1">
        <p className="break-words text-ink">
          <span className="font-semibold">{ROLE[step.agent]}</span>
          {step.subtask_no !== null && <span className="text-ink-muted"> · {step.subtask}</span>}
        </p>
        <p className="task-meta">
          {step.tier && <span className="task-chip">{tierLabel(step.tier)}</span>}
          {step.model && <span className="break-all">{step.model}</span>}
          <span>{step.complexity}</span>
          {step.seconds !== null && <span>{formatSeconds(step.seconds)}</span>}
          {step.retries > 0 && <span>retried {step.retries}×</span>}
        </p>
        {step.error && <p className="break-words text-danger">{step.error}</p>}
        {step.note && <p className="break-words text-ink-muted">{step.note}</p>}
      </div>
      {step.cost !== null && <span className="task-cost">{formatCost(step.cost)}</span>}
    </li>
  );
}

type Props = {
  chatId: number | null;
  messageId: number | null;
  plan: PlanItem[];
  steps: AgentStep[]; // empty after a reload: fetched here
  localOnly: boolean;
  open: boolean;
  onToggle: () => void;
};

export default function TaskSteps({ chatId, messageId, plan, steps, localOnly, open, onToggle }: Props) {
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

  return (
    <section className="task-panel" data-testid="task-steps">
      <button type="button" aria-expanded={open} onClick={onToggle} className="task-toggle">
        {open ? <ChevronDownIcon className="size-4" /> : <ChevronRightIcon className="size-4" />}
        Steps
        {localOnly && <span className="task-chip">All steps on this computer</span>}
      </button>
      {open && (
        <div className="task-body">
          {shownPlan.length > 0 && (
            <div>
              <p className="font-semibold text-ink">Plan</p>
              <ol className="list-decimal pl-5 text-ink-muted">
                {shownPlan.map((item) => (
                  <li key={item.number} className="break-words">
                    {item.title}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {problem && (
            <p role="alert" className="text-danger">
              {problem}
            </p>
          )}
          {shownSteps.length === 0 && !problem && <p className="text-ink-muted">Loading the steps...</p>}
          <ul className="task-list">
            {shownSteps.map((step) => (
              <StepRow key={step.position} step={step} />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
