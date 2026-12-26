"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ArrowUpIcon, CloseIcon, GlobeIcon, PaperclipIcon, RouteIcon, StopIcon } from "@/components/icons";
import { getAgentSettings, type AgentSettings } from "@/lib/agents";
import { getWebSettings, type WebSettings } from "@/lib/web";

import AttachmentChips from "./attachment-chips";
import { useChat } from "./chat-provider";
import ScopeMenu from "./scope-menu";
import type { Attachments } from "./use-attachments";
import { useScope, type Scope } from "./use-scope";

// The message box at the bottom of the chat. Enter sends, Shift+Enter makes a new line.
// While a reply is being written the Send button becomes "Stop generating" (amber: the live point).
// The paperclip attaches files; the menu beside it says which documents answers come from.
// The text lives in the chat screen (value / onChange), so the starter prompts can fill it.
type Props = {
  value: string;
  onChange: (value: string) => void;
  attachments: Attachments;
};

function scopeLabel(scope: Scope): string {
  if (scope.mode === "off") return "Answers use no documents";
  if (scope.mode === "all") return "Answers use all your documents";
  if (scope.mode === "project") return "Answers use this project's documents, when it has any";
  if (scope.mode === "collection") return "Answers use one collection";
  const count = scope.documentIds.length;
  return count === 0 ? "No document chosen yet" : `Answers use ${count} chosen ${count === 1 ? "document" : "documents"}`;
}

export default function Composer({ value, onChange, attachments }: Props) {
  const { phase, send, stop, activeChatId, taskMode, setTaskMode, suggestTask, runAsTask, dismissSuggestion } = useChat();
  const { webMode, setWebMode, suggestWeb, runWithWeb, dismissWebSuggestion } = useChat();
  const [web, setWeb] = useState<WebSettings | null>(null); // the Web chip only shows when it works
  const [agents, setAgents] = useState<AgentSettings | null>(null); // asked when Task mode is switched on
  const { project } = useChat();
  const [scope, setScope] = useScope(activeChatId, project !== null);
  const picker = useRef<HTMLInputElement>(null);
  const streaming = phase === "streaming";

  // Asked again after each task, so "tasks left today" stays right.
  useEffect(() => {
    if (!taskMode || streaming) return;
    let gone = false;
    getAgentSettings()
      .then((found) => !gone && setAgents(found))
      .catch(() => {}); // the hint is extra: sending still works, and says why if it cannot
    return () => {
      gone = true;
    };
  }, [taskMode, streaming]);

  // Asked when the composer opens and after each reply, so "searches left today" stays right.
  useEffect(() => {
    if (streaming) return;
    let gone = false;
    getWebSettings()
      .then((found) => !gone && setWeb(found))
      .catch(() => {}); // without an answer the chip stays hidden
    return () => {
      gone = true;
    };
  }, [streaming]);
  const webReady = web?.available === true;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!value.trim() || phase !== "idle") return;
    void send(value);
    attachments.clearReady();
    onChange("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div>
      {suggestTask && !taskMode && phase === "idle" && (
        <div className="task-suggest" role="status">
          <button type="button" onClick={() => void runAsTask()} className="task-suggest-run">
            <RouteIcon className="size-4 shrink-0" />
            This looks complex. Run it as a multi-step task?
          </button>
          <button type="button" aria-label="Dismiss" title="Dismiss" onClick={dismissSuggestion} className="task-suggest-close">
            <CloseIcon className="size-4" />
          </button>
        </div>
      )}
      {webReady && suggestWeb && !webMode && phase === "idle" && (
        <div className="task-suggest" role="status">
          <button type="button" onClick={() => void runWithWeb()} className="task-suggest-run">
            <GlobeIcon className="size-4 shrink-0" />
            This may need current information. Search the web?
          </button>
          <button type="button" aria-label="Dismiss web suggestion" title="Dismiss" onClick={dismissWebSuggestion} className="task-suggest-close">
            <CloseIcon className="size-4" />
          </button>
        </div>
      )}
      <AttachmentChips attachments={attachments} />
      <form
        onSubmit={submit}
        className="rounded-composer border border-line-strong bg-raised px-2.5 pb-2 pt-3 shadow-soft focus-within:border-accent focus-within:ring-[3px] focus-within:ring-accent-soft"
      >
        <label htmlFor="message" className="sr-only">
          Message Synoras AI
        </label>
        <textarea
          id="message"
          rows={1}
          value={value}
          maxLength={8000}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Message Synoras AI"
          className="block max-h-52 min-h-10 w-full resize-none overflow-y-auto bg-transparent px-2 py-1 text-[15px] leading-6 text-ink [field-sizing:content] focus:outline-none"
        />
        <div className="mt-1 flex items-center gap-0.5 sm:gap-1.5">
          <input
            ref={picker}
            type="file"
            multiple
            accept=".pdf,.txt,.md"
            className="sr-only"
            tabIndex={-1}
            aria-label="Choose files to attach"
            onChange={(event) => {
              const files = Array.from(event.target.files ?? []);
              event.target.value = "";
              if (files.length) void attachments.add(files);
            }}
          />
          <button
            type="button"
            aria-label="Attach files"
            title="Attach PDF, TXT or Markdown files"
            onClick={() => picker.current?.click()}
            className="inline-flex size-10 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-surface-hover hover:text-ink"
          >
            <PaperclipIcon />
          </button>
          <ScopeMenu scope={scope} onScope={setScope} refreshKey={attachments.uploaded} inProject={project !== null} />
          <button
            type="button"
            aria-pressed={taskMode}
            title="Task mode: a planner, researcher, reviewer and responder work on your message"
            onClick={() => setTaskMode(!taskMode)}
            className="task-mode"
          >
            <RouteIcon className="size-4" />
            {/* Icon only on phones: the document menu beside it needs the room. */}
            <span className="max-sm:sr-only">Task mode</span>
          </button>
          {webReady && (
            <button
              type="button"
              aria-pressed={webMode}
              title="Web: search the internet for this chat's next messages"
              onClick={() => setWebMode(!webMode)}
              className="task-mode"
            >
              <GlobeIcon className="size-4" />
              <span className="max-sm:sr-only">Web</span>
            </button>
          )}
          {streaming ? (
            <button
              type="button"
              onClick={stop}
              aria-label="Stop generating"
              title="Stop generating"
              className="ml-auto inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-live text-live-ink hover:opacity-90"
            >
              <StopIcon />
            </button>
          ) : (
            <button
              type="submit"
              aria-label="Send message"
              disabled={phase !== "idle" || !value.trim()}
              className="ml-auto inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-accent-ink hover:bg-accent-hover disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-ink-muted"
            >
              <ArrowUpIcon />
            </button>
          )}
        </div>
      </form>
      {taskMode && (
        <p className="mt-1.5 text-center text-xs text-ink-muted" data-testid="task-hint">
          Task mode: several agents, slower than a normal reply.
          {agents?.local_only && " All steps stay on this computer."}
          {agents && ` ${Math.max(agents.max_tasks_per_day - agents.used_today, 0)} of ${agents.max_tasks_per_day} tasks left today.`}
        </p>
      )}
      {webReady && webMode && (
        <p className="mt-1.5 text-center text-xs text-ink-muted" data-testid="web-hint">
          Web is on: a short search query is sent to Tavily. {Math.max(web.max_per_day - web.used_today, 0)} of {web.max_per_day} searches
          left today.
        </p>
      )}
      <p className="mt-1.5 text-center text-xs text-ink-muted" data-testid="scope-label">
        {scopeLabel(scope)}
      </p>
      <p className="text-center text-xs text-ink-faint">Synoras AI can make mistakes. Check important information.</p>
    </div>
  );
}
