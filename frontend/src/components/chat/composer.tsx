"use client";

import { useRef, type FormEvent, type KeyboardEvent } from "react";

import { ArrowUpIcon, PaperclipIcon, StopIcon } from "@/components/icons";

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
  if (scope.mode === "collection") return "Answers use one collection";
  const count = scope.documentIds.length;
  return count === 0 ? "No document chosen yet" : `Answers use ${count} chosen ${count === 1 ? "document" : "documents"}`;
}

export default function Composer({ value, onChange, attachments }: Props) {
  const { phase, send, stop, activeChatId } = useChat();
  const [scope, setScope] = useScope(activeChatId);
  const picker = useRef<HTMLInputElement>(null);
  const streaming = phase === "streaming";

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
        <div className="mt-1 flex items-center gap-1.5">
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
          <ScopeMenu scope={scope} onScope={setScope} refreshKey={attachments.uploaded} />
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
      <p className="mt-1.5 text-center text-xs text-ink-muted" data-testid="scope-label">
        {scopeLabel(scope)}
      </p>
      <p className="text-center text-xs text-ink-faint">Synoras AI can make mistakes. Check important information.</p>
    </div>
  );
}
