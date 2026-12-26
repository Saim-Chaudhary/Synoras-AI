"use client";

import { useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import MemoryNotice from "@/components/memory/memory-notice";
import TrackingNotice from "@/components/projects/tracking-notice";
import MemoryRecheck from "@/components/memory/memory-recheck";
import { Appear } from "@/components/motion/safe-motion";

import { takeChatDraft } from "./chat-draft";
import ChatMascot from "./chat-mascot";
import { useChat } from "./chat-provider";
import Composer from "./composer";
import EmptyChat, { Starters } from "./empty-chat";
import MessageItem from "./message-item";
import { useAttachments } from "./use-attachments";

// The middle of the app: the messages (or the greeting, a loading text, or an error) and the message box.
export default function ChatScreen() {
  const { messages, phase, loadError, banner, activeChatId, project, retryOpen, regenerate, editLast } = useChat();
  const scroller = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const [draft, setDraft] = useState(""); // the text in the message box
  const attachments = useAttachments(activeChatId, project?.project_id ?? null);
  const [dragging, setDragging] = useState(false);

  // Another page may have left a question to start with ("Ask about this").
  useEffect(() => {
    const timer = setTimeout(() => {
      const waiting = takeChatDraft();
      if (!waiting) return;
      setDraft(waiting);
      document.getElementById("message")?.focus();
    }, 0);
    return () => clearTimeout(timer);
  }, []);

  // Sending a message always jumps back to the bottom.
  useEffect(() => {
    if (phase === "streaming") stickToBottom.current = true;
  }, [phase]);

  // Follow the new text, unless the user scrolled up to read something earlier.
  useEffect(() => {
    const box = scroller.current;
    if (box && stickToBottom.current) box.scrollTop = box.scrollHeight;
  });

  function handleScroll() {
    const box = scroller.current;
    if (box) stickToBottom.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  }

  // A starter prompt only fills the message box and puts the cursor there.
  function pickStarter(text: string) {
    setDraft(text);
    document.getElementById("message")?.focus();
  }

  const lastUser = messages.map((m) => m.sender).lastIndexOf("user");
  const lastReply = messages.length > 0 && messages[messages.length - 1].sender === "assistant" ? messages.length - 1 : -1;
  const busy = phase !== "idle";
  // A new chat: the greeting, the message box and the ideas sit together in the middle. The message
  // box stays the same element when the first message is sent, so the keyboard focus stays in it.
  const empty = !loadError && phase !== "loading" && messages.length === 0;

  let content;
  if (loadError) {
    content = (
      <div className="flex flex-1 flex-col items-center justify-center gap-4 text-center">
        <p role="alert" className="max-w-md rounded-control border border-danger-line bg-danger-soft px-4 py-3 text-danger">
          {loadError}
        </p>
        {activeChatId !== null && (
          <button type="button" onClick={retryOpen} className={buttonClass("secondary")}>
            Try again
          </button>
        )}
      </div>
    );
  } else if (phase === "loading") {
    content = (
      <p role="status" className="flex flex-1 items-center justify-center text-ink-muted">
        Loading chat...
      </p>
    );
  } else if (empty) {
    content = <EmptyChat />;
  } else {
    content = (
      <div className="space-y-6 py-6">
        {messages.map((message, index) => (
          <Appear key={message.key} appear={phase === "streaming"}>
            <MessageItem
              message={message}
              isLastUser={index === lastUser}
              isLastReply={index === lastReply}
              live={index === lastReply}
              busy={busy}
              onEdit={(text) => void editLast(text)}
              onRegenerate={() => void regenerate()}
            />
          </Appear>
        ))}
        {/* The live mascot sits beside the newest reply; this one is for a failure with no reply yet. */}
        {lastReply === -1 && <ChatMascot />}
      </div>
    );
  }

  return (
    // Files can be dropped anywhere on the chat.
    <div
      data-testid="chat-drop"
      onDragOver={(event) => {
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        const files = Array.from(event.dataTransfer.files);
        if (files.length) void attachments.add(files);
      }}
      className={`flex h-full min-h-0 flex-col ${empty ? "overflow-y-auto" : ""} ${dragging ? "bg-accent-soft" : ""}`}
    >
      {/* Screen readers hear "writing" and "finished", not every word as it arrives. */}
      <p className="sr-only" role="status">
        {phase === "streaming" ? "Writing a reply" : ""}
      </p>
      <div ref={scroller} onScroll={handleScroll} className={empty ? "mt-auto shrink-0 pt-6" : "min-h-0 flex-1 overflow-y-auto"}>
        <div className="mx-auto flex min-h-full w-full max-w-[48rem] flex-col px-4 sm:px-6">{content}</div>
      </div>
      <div className={`mx-auto w-full max-w-[48rem] shrink-0 px-4 pb-3 sm:px-6 ${empty ? "mb-auto" : ""}`}>
        {banner && (
          <p role="alert" className="mb-3 rounded-control border border-danger-line bg-danger-soft px-4 py-2 text-sm text-danger">
            {banner}
          </p>
        )}
        <TrackingNotice />
        <MemoryRecheck />
        <MemoryNotice />
        {dragging && <p role="status" className="mb-2 text-center text-sm text-ink">Drop the files to attach them.</p>}
        <Composer value={draft} onChange={setDraft} attachments={attachments} />
        {empty && <Starters onPick={pickStarter} />}
      </div>
    </div>
  );
}
