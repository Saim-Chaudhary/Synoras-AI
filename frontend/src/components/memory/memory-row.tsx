"use client";

// One memory as a compact row: the text, two small chips, and a "more" menu. Pressing the text
// opens the details (how fresh it is, where it came from, when it was saved). Edit and Delete
// happen inside the row. In select mode the row gets a tick box.

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";

import ConfirmBox from "@/components/confirm-box";
import { AlertIcon, ChevronDownIcon, ChevronRightIcon, MoreIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  confirmMemory,
  deleteMemory,
  freshnessText,
  percent,
  typeLabel,
  updateMemory,
  type Memory,
} from "@/lib/memories";
import { useDismiss } from "@/lib/use-dismiss";

import MemoryForm from "./memory-form";

// What the page does with rows. The same object is handed to every list.
export type RowActions = {
  selecting: boolean;
  selected: ReadonlySet<number>;
  onSelect: (memoryId: number, on: boolean) => void;
  onChanged: (message: string) => void; // something changed: show the message and load again
  onHistory: (memory: Memory) => void;
};

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

type Props = RowActions & { memory: Memory; startEditing?: boolean };

export default function MemoryRow({ memory, startEditing = false, selecting, selected, onSelect, onChanged, onHistory }: Props) {
  const [open, setOpen] = useState(startEditing);
  const [mode, setMode] = useState<"view" | "edit" | "delete">(startEditing ? "edit" : "view");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const archived = memory.status === "archived";
  const needsCheck = memory.status === "needs_check";
  const fresh = percent(memory);
  const detailsId = `memory-details-${memory.memory_id}`;

  async function act(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChanged(done);
    } catch (problem) {
      setError(messageOf(problem));
      setOpen(true);
    } finally {
      setBusy(false);
    }
  }

  function start(next: "edit" | "delete") {
    setMode(next);
    setOpen(true);
  }

  const items = [
    ...(archived
      ? []
      : [{ label: "Still true", run: () => void act(() => confirmMemory(memory.memory_id), "Thanks. Marked as still true.") }]),
    { label: "Edit", run: () => start("edit") },
    {
      label: archived ? "Make active" : "Archive",
      run: () =>
        void act(
          () => updateMemory(memory.memory_id, { status: archived ? "active" : "archived" }),
          archived ? "Moved back to your active memories." : "Archived. It is no longer used or checked.",
        ),
    },
    { label: "History", run: () => onHistory(memory) },
    { label: "Delete", run: () => start("delete"), danger: true },
  ];

  return (
    <li id={`memory-${memory.memory_id}`}>
      <div className="memory-row">
        {selecting && (
          <label className="memory-check">
            <input
              type="checkbox"
              className="size-4"
              checked={selected.has(memory.memory_id)}
              onChange={(event) => onSelect(memory.memory_id, event.target.checked)}
            />
            <span className="sr-only">Select: {memory.text}</span>
          </label>
        )}
        <button type="button" className="memory-row-main" aria-expanded={open} aria-controls={detailsId} onClick={() => setOpen(!open)}>
          <span className="memory-row-text">{memory.text}</span>
          <span className="mt-1 flex flex-wrap items-center gap-1.5">
            <span className="memory-chip">{typeLabel(memory.type)}</span>
            <span className="memory-chip">{memory.category}</span>
            {needsCheck && (
              <span className="memory-chip !bg-live-soft !text-ink">
                <AlertIcon className="size-3.5" />
                Needs a check
              </span>
            )}
          </span>
        </button>
        <MoreMenu label={memory.text} items={items} disabled={busy} />
      </div>

      {open && (
        <div id={detailsId} className="memory-row-details">
          {mode === "edit" ? (
            <MemoryForm
              idPrefix={`edit-${memory.memory_id}`}
              initial={{ text: memory.text, type: memory.type, category: memory.category }}
              submitLabel="Save changes"
              busyLabel="Saving..."
              onCancel={() => setMode("view")}
              onSubmit={async (values) => {
                await updateMemory(memory.memory_id, values);
                setMode("view");
                onChanged("Saved. Editing counts as confirming it, so it is fresh again.");
              }}
            />
          ) : (
            <>
              {archived ? (
                <p className="text-xs text-ink-muted">{freshnessText(memory)}</p>
              ) : (
                <div className="max-w-sm">
                  <div
                    role="meter"
                    aria-label="How fresh this memory is"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={fresh}
                    aria-valuetext={`${fresh}% sure. ${freshnessText(memory)}`}
                    className="h-1.5 overflow-hidden rounded-full bg-line"
                  >
                    <div className={`h-full rounded-full ${needsCheck ? "bg-ink-muted" : "bg-accent"}`} style={{ width: `${fresh}%` }} />
                  </div>
                  <p className="mt-1 text-xs text-ink-muted">
                    {fresh}% sure · {freshnessText(memory)}
                  </p>
                </div>
              )}
              <p className="flex flex-wrap items-center gap-x-1 text-xs text-ink-muted">
                {memory.source_chat_id !== null ? (
                  <Link href={`/chat/${memory.source_chat_id}`} className="inline-flex min-h-10 items-center underline underline-offset-2 hover:text-ink">
                    From a chat
                  </Link>
                ) : (
                  <span className="py-2">Added by you (or its chat was deleted)</span>
                )}
                <span>· Saved {formatDate(memory.created_at)}</span>
              </p>
              {mode === "delete" && (
                <ConfirmBox
                  title="Delete this memory?"
                  detail="It will be removed for good, together with its history."
                  busy={busy}
                  error={error}
                  onCancel={() => {
                    setMode("view");
                    setError(null);
                  }}
                  onConfirm={() => void act(() => deleteMemory(memory.memory_id), "Memory deleted.")}
                />
              )}
            </>
          )}
          {error && mode !== "delete" && (
            <p role="alert" className="mt-2 flex items-start gap-1.5 text-sm text-danger">
              <AlertIcon className="mt-0.5 size-4 shrink-0" />
              {error}
            </p>
          )}
        </div>
      )}
    </li>
  );
}

type Item = { label: string; run: () => void; danger?: boolean };

// The "more" menu. Arrows, Home and End move, Enter chooses, Escape and Tab close.
function MoreMenu({ label, items, disabled }: { label: string; items: Item[]; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [up, setUp] = useState(false); // near the bottom of the window it opens upwards
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, box, trigger);

  const entries = () => [...(box.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])];
  useEffect(() => {
    if (open) box.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
  }, [open]);

  function keys(event: KeyboardEvent) {
    if (event.key === "Tab") return close();
    const all = entries();
    const at = all.indexOf(document.activeElement as HTMLButtonElement);
    const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    all[(next + all.length) % all.length]?.focus();
  }

  return (
    <div ref={box} className="relative shrink-0">
      <button
        ref={trigger}
        type="button"
        className="memory-icon-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Actions for: ${label}`}
        disabled={disabled}
        onClick={() => {
          setUp((trigger.current?.getBoundingClientRect().bottom ?? 0) > window.innerHeight - 240);
          setOpen(!open);
        }}
      >
        <MoreIcon className="size-5" />
      </button>
      {open && (
        <div role="menu" aria-label="Memory actions" onKeyDown={keys} className={`memory-menu menu-pop ${up ? "bottom-full" : "top-full"}`}>
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role="menuitem"
              tabIndex={-1}
              className={`memory-menu-item ${item.danger ? "!text-danger" : ""}`}
              onClick={() => {
                close();
                trigger.current?.focus();
                item.run();
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// The header of one category in the grouped view.
export function GroupHeader({ name, count, open, onToggle }: { name: string; count: number; open: boolean; onToggle: () => void }) {
  const Chevron = open ? ChevronDownIcon : ChevronRightIcon;
  return (
    <h2>
      <button type="button" className="memory-group-header" aria-expanded={open} onClick={onToggle}>
        <Chevron className="size-4 text-ink-muted" />
        <span className="min-w-0 flex-1 truncate capitalize">{name}</span>
        <span className="memory-chip" aria-label={`${count} memories`}>
          {count}
        </span>
      </button>
    </h2>
  );
}
