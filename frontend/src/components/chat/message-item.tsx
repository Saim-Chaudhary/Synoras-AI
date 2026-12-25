"use client";

import { useEffect, useRef, useState } from "react";

import { AnimatedMark } from "@/components/animated-mark";
import { useShell } from "@/components/app-shell/shell-context";
import { buttonClass } from "@/components/button";
import { ICON_BUTTON_CLASS } from "@/components/icon-button";
import { PencilIcon, RefreshIcon } from "@/components/icons";
import UsedMemories from "@/components/memory/used-memories";
import ProjectNotesChip from "@/components/projects/project-notes-chip";
import Mascot from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";
import { formatCost, formatSeconds, plannedTierFromNote, tierLabel } from "@/lib/format";

import { useChat, type UiMessage } from "./chat-provider";
import CopyButton from "./copy-button";
import Markdown from "./markdown";
import ReplySources, { retrievalSummary } from "./reply-sources";
import TaskSteps from "./task-steps";
import WebSources from "./web-sources";
import PlanProject from "./plan-project";

const TIER_RANK: Record<string, number> = { local: 0, small_cloud: 1, strong_cloud: 2 };

// The small note under each reply: tier used, model, complexity, time and estimated cost.
// Numbers are in the mono face so the columns of digits line up from one reply to the next.
function RoutingNote({ message }: { message: UiMessage }) {
  const routing = message.routing;
  if (!routing) return null;
  const planned = plannedTierFromNote(routing.note);
  const parts = [
    tierLabel(routing.tier),
    routing.model,
    `${routing.complexity} complexity`,
    formatSeconds(routing.seconds),
    `est. ${formatCost(routing.estimated_cost_usd)}`,
  ];
  if (planned && planned !== routing.tier) {
    // Going down means the question was rated for a stronger model than the one that answered.
    const down = TIER_RANK[planned] > TIER_RANK[routing.tier];
    parts.push(
      down ? `fell back from ${routing.complexity} (${tierLabel(planned)} unavailable)` : `fell back from ${tierLabel(planned)}`,
    );
  }
  if (message.stopped) parts.push("stopped");
  const searches = message.web?.searches ?? 0;
  if (searches > 0) parts.push(`Web · ${searches} ${searches === 1 ? "search" : "searches"}`);
  if (message.retrieval) parts.push(retrievalSummary(message.retrieval));
  return (
    <p className="font-mono text-xs tabular-nums leading-5 text-ink-faint" data-testid="routing-note">
      {parts.join(" · ")}
    </p>
  );
}

const TASK_STATUS: Record<string, string> = { partial: "partial result", cancelled: "stopped", failed: "failed" };

// The line under a Task mode answer: the totals of all its steps. Pressing it opens the steps.
function TaskLine({ message, onOpen }: { message: UiMessage; onOpen: () => void }) {
  const task = message.task?.summary;
  if (!task) return null;
  const parts = [
    "Task",
    `${task.steps} ${task.steps === 1 ? "step" : "steps"}`,
    [...task.tiers.map(tierLabel), ...(task.web_searches > 0 ? ["Web"] : [])].join(" + "),
    task.seconds === null ? "" : formatSeconds(task.seconds),
    `est. ${formatCost(task.estimated_cost_usd)}`,
    TASK_STATUS[task.status] ?? "",
    message.retrieval ? retrievalSummary(message.retrieval) : "",
  ];
  return (
    <button type="button" onClick={onOpen} className="task-line" data-testid="routing-note">
      {parts.filter(Boolean).join(" · ")}
    </button>
  );
}

// True for a moment when a reply stops being written: the avatar's one happy blink.
function useCheer(pending: boolean): boolean {
  const [cheer, setCheer] = useState(false);
  const was = useRef(pending);
  useEffect(() => {
    const finished = was.current && !pending;
    was.current = pending;
    if (!finished) return;
    const on = setTimeout(() => setCheer(true), 0);
    const off = setTimeout(() => setCheer(false), 800);
    return () => {
      clearTimeout(on);
      clearTimeout(off);
    };
  }, [pending]);
  return cheer;
}

type Props = {
  message: UiMessage;
  isLastUser: boolean; // can be edited
  isLastReply: boolean; // can be regenerated
  busy: boolean; // a reply is being written, so no actions
  live: boolean; // the newest reply: its mascot shows what is happening now
  onEdit: (text: string) => void;
  onRegenerate: () => void;
};

export default function MessageItem({ message, isLastUser, isLastReply, busy, live, onEdit, onRegenerate }: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [showMascot] = useShowMascot(); // then a mascot stands beside every reply
  const [source, setSource] = useState<number | null>(null); // the cited passage being read
  const cheer = useCheer(message.pending);
  const { showAnswerGraph, mascot, activeChatId, stopping, planCreated } = useChat();
  const [stepsOpen, setStepsOpen] = useState<boolean | null>(null); // null = open while it runs
  const { panelOpen, togglePanel } = useShell();

  if (message.sender === "user") {
    if (editing) {
      return (
        <div className="ml-auto w-full max-w-[80%] space-y-2">
          <label htmlFor="edit-message" className="sr-only">
            Edit your message
          </label>
          <textarea
            id="edit-message"
            autoFocus
            rows={3}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            className="block w-full resize-y rounded-card border border-accent bg-raised px-4 py-3 text-ink focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setEditing(false)} className={buttonClass("secondary")}>
              Cancel
            </button>
            <button
              type="button"
              disabled={!draft.trim() || busy}
              onClick={() => {
                setEditing(false);
                onEdit(draft);
              }}
              className={buttonClass("primary")}
            >
              Save and resend
            </button>
          </div>
        </div>
      );
    }
    return (
      <div className="ml-auto flex max-w-[80%] flex-col items-end">
        <div className="whitespace-pre-wrap break-words rounded-2xl rounded-br-sm bg-accent-soft px-4 py-2.5 text-[15px] leading-6 text-ink">
          {message.text}
        </div>
        {message.failed && (
          <p className="mt-1 text-xs text-danger" role="status">
            Not sent.
          </p>
        )}
        <div className="mt-1 flex">
          <CopyButton text={message.text} label="Copy message" />
          {isLastUser && !busy && message.id !== null && (
            <button
              type="button"
              aria-label="Edit message"
              title="Edit message"
              className={ICON_BUTTON_CLASS}
              onClick={() => {
                setDraft(message.text);
                setEditing(true);
              }}
            >
              <PencilIcon className="size-4" />
            </button>
          )}
        </div>
      </div>
    );
  }

  // assistant: the mascot, then the answer without a bubble, like a page
  const current = live ? mascot : null;
  return (
    <div className="flex gap-3">
      {showMascot && (
        <div
          className="w-9 shrink-0"
          data-still={current ? undefined : true} // older replies stand still
          data-gesture={current?.state === "routing" && message.pending ? "glance" : undefined}
        >
          <Mascot
            avatar
            cheer={cheer && !message.error}
            state={current?.state ?? "idle"}
            tier={current?.tier}
            size={36}
            interactive={current !== null}
            announce={current !== null}
            tipAlign="left"
          />
        </div>
      )}
      <div className="min-w-0 flex-1 space-y-2">
      {message.task && (
        <TaskSteps
          chatId={activeChatId}
          messageId={message.id}
          plan={message.task.plan}
          steps={message.task.steps}
          summary={message.task.summary}
          localOnly={message.task.localOnly}
          open={stepsOpen ?? message.pending}
          onToggle={() => setStepsOpen(!(stepsOpen ?? message.pending))}
        />
      )}
      {message.text && (
        <div className="font-reply text-[16.5px] leading-7">
          <Markdown
            text={message.text}
            citations={[...(message.retrieval?.sources ?? []), ...(message.web?.results ?? [])].map((s) => s.number)}
            onCite={(number) => {
              // a web number opens its page; a document number opens the passage
              const page = message.web?.results.find((r) => r.number === number);
              if (page) window.open(page.url, "_blank", "noopener,noreferrer");
              else setSource(number);
            }}
          />
        </div>
      )}
      {message.retrieval && !message.pending && (
        <ReplySources
          retrieval={message.retrieval}
          open={source}
          onOpen={setSource}
          onShowGraph={
            message.id === null
              ? undefined
              : () => {
                  showAnswerGraph(message.id!);
                  if (!panelOpen) togglePanel();
                }
          }
        />
      )}
      {!message.pending && message.web && <WebSources web={message.web} chips={!message.task} />}
      {!message.pending && message.plan && message.id !== null && activeChatId !== null && (
        <PlanProject
          chatId={activeChatId}
          messageId={message.id}
          plan={message.plan}
          onCreated={(plan, movedAs) => planCreated(message.id!, plan, movedAs)}
        />
      )}
      {!message.pending && message.memoriesUsed.length > 0 && <UsedMemories memories={message.memoriesUsed} />}
      {!message.pending && message.projectNotesUsed !== null && <ProjectNotesChip projectId={message.projectNotesUsed} />}
      {message.pending && (
        <p className="flex items-center gap-2 text-sm text-ink-muted">
          {/* Thinking: the moving logo. Writing: a small coral dot that pulses (the "live point"). */}
          {message.text ? (
            <span aria-hidden="true" className="live-pulse ml-1.5 mr-1 inline-block size-2.5 rounded-full bg-live" />
          ) : (
            !showMascot && <AnimatedMark size={22} mode="thinking" label="" />
          )}
          {stopping && message.task ? "Stopping after this step..." : (message.notice ?? (message.text ? "Writing..." : "Thinking..."))}
        </p>
      )}
      {message.error && (
        <p role="alert" className="rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
          {message.error}
        </p>
      )}
      {!message.pending && (
        <div>
          <RoutingNote message={message} />
          <TaskLine message={message} onOpen={() => setStepsOpen(true)} />
          <div className="-ml-2 mt-1 flex">
            {message.text && <CopyButton text={message.text} label="Copy reply" />}
            {isLastReply && !busy && (
              <button type="button" aria-label="Regenerate" title="Regenerate" className={ICON_BUTTON_CLASS} onClick={onRegenerate}>
                <RefreshIcon className="size-4" />
              </button>
            )}
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
