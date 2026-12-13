"use client";

// "Is this still true?" cards above the message box (decisions A52, A59). The server gives at most
// two per chat. They never block sending a message. Still true, Change and Remove answer the
// question; Later hides the card for this chat (kept in this browser) without changing anything.

import { useCallback, useRef, useState } from "react";

import { useChat } from "@/components/chat/chat-provider";
import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { ApiError } from "@/lib/api";
import { confirmMemory, deleteMemory, recheckMemories, updateMemory, type Memory } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

import { useMemoryState } from "./memory-provider";
import { addLater, readLater } from "./recheck-storage";

type Loaded = { chatId: number; memories: Memory[] };

export default function MemoryRecheck() {
  const { activeChatId } = useChat();
  const { enabled, refreshSummary } = useMemoryState();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const asked = useRef<number | null>(null); // the chat we already asked about (one question per chat)

  // Asked once when a chat is open (and again for the first message of a new chat, when it gets
  // its number). Not when memory is off. A failure is silent: it is only a question.
  const load = useCallback(async () => {
    if (!enabled || activeChatId === null) return;
    if (asked.current === activeChatId) return;
    asked.current = activeChatId;
    try {
      const memories = await recheckMemories(activeChatId);
      setLoaded({ chatId: activeChatId, memories });
    } catch {
      setLoaded({ chatId: activeChatId, memories: [] });
    }
  }, [enabled, activeChatId]);
  useLoad(load);

  if (!enabled || activeChatId === null || loaded?.chatId !== activeChatId) return null;
  const later = readLater(activeChatId);
  const cards = loaded.memories.filter((m) => !later.includes(m.memory_id));

  function remove(memoryId: number, text: string) {
    setLoaded((old) => (old ? { ...old, memories: old.memories.filter((m) => m.memory_id !== memoryId) } : old));
    setMessage(text);
    void refreshSummary();
    // The button that was pressed is gone: keyboard focus goes to the message box, not to nowhere.
    setTimeout(() => {
      if (document.activeElement === document.body) document.getElementById("message")?.focus();
    }, 0);
  }

  if (cards.length === 0 && !message) return null;

  return (
    <section aria-label="Memory check" className="mb-3 max-h-[45vh] space-y-2 overflow-y-auto">
      {cards.map((memory) => (
        <RecheckCard
          key={memory.memory_id}
          memory={memory}
          onAnswered={remove}
          onLater={() => {
            addLater(activeChatId, memory.memory_id);
            setLoaded({ ...loaded }); // draw again without it
          }}
        />
      ))}
      <p aria-live="polite" className="text-sm text-ink-muted">
        {message}
      </p>
    </section>
  );
}

function RecheckCard({
  memory,
  onAnswered,
  onLater,
}: {
  memory: Memory;
  onAnswered: (memoryId: number, message: string) => void;
  onLater: () => void;
}) {
  const [mode, setMode] = useState<"ask" | "change" | "remove">("ask");
  const [text, setText] = useState(memory.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onAnswered(memory.memory_id, done);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  return (
    <div className="rounded-card border border-line bg-raised p-3 text-sm shadow-soft">
      <p className="text-ink-muted">Is this still true?</p>
      {mode === "change" ? (
        <form
          className="mt-1"
          onSubmit={(event) => {
            event.preventDefault();
            if (text.trim()) void act(() => updateMemory(memory.memory_id, { text: text.trim() }), "Updated. Thanks.");
          }}
        >
          <label htmlFor={`recheck-${memory.memory_id}`} className="sr-only">
            Correct this memory
          </label>
          <textarea
            id={`recheck-${memory.memory_id}`}
            autoFocus
            rows={2}
            maxLength={500}
            value={text}
            onFocus={(event) => event.currentTarget.setSelectionRange(text.length, text.length)} // typing continues at the end
            onChange={(event) => setText(event.target.value)}
            className="block w-full rounded-control border border-line-strong bg-raised px-3 py-2 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="submit" disabled={busy || !text.trim()} className={buttonClass("primary", "!px-3")}>
              {busy ? "Saving..." : "Save"}
            </button>
            <button type="button" onClick={() => setMode("ask")} className={buttonClass("secondary", "!px-3")}>
              Cancel
            </button>
          </div>
          {error && (
            <p role="alert" className="mt-2 text-danger">
              {error}
            </p>
          )}
        </form>
      ) : (
        <div className="mt-0.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="min-w-0 text-base text-ink">{memory.text}</p>
          {mode === "ask" && (
            <div className="flex flex-wrap gap-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => void act(() => confirmMemory(memory.memory_id), "Thanks. Marked as still true.")}
                className={buttonClass("primary", "!px-3")}
              >
                Still true
              </button>
              <button type="button" disabled={busy} onClick={() => setMode("change")} className={buttonClass("secondary", "!px-3")}>
                Change
              </button>
              <button type="button" disabled={busy} onClick={() => setMode("remove")} className={buttonClass("secondary", "!px-3")}>
                Remove
              </button>
              <button type="button" disabled={busy} onClick={onLater} className={buttonClass("quiet", "!px-3")}>
                Later
              </button>
            </div>
          )}
        </div>
      )}

      {mode === "remove" && (
        <div className="mt-2">
          <ConfirmBox
            title="Remove this memory?"
            detail="It will be deleted for good."
            confirmLabel="Remove"
            busy={busy}
            error={error}
            onCancel={() => setMode("ask")}
            onConfirm={() => void act(() => deleteMemory(memory.memory_id), "Removed from memory.")}
          />
        </div>
      )}

      {mode === "ask" && error && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
