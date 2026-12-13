"use client";

// The page /memory: everything Synoras remembers, in tabs (Active, Needs check, Archived,
// Conflicts), with search and filters, add, edit, history and the danger zone (decisions A58).
// The whole list (at most 200 memories per person) is loaded once and filtered here, so
// searching and switching tabs is instant; every action updates the list from the answer.

import { useCallback, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { buttonClass } from "@/components/button";
import { AlertIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { NoMemoriesArt } from "@/components/illustrations/empty-states";
import { ApiError } from "@/lib/api";
import { addMemory, listConflicts, listMemories, typeLabel, TYPES, type Memory, type MemoryConflict, type MemoryType } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

import ConflictsTab from "./conflicts-tab";
import DangerZone from "./danger-zone";
import HistoryDialog from "./history-dialog";
import MemoryCard from "./memory-card";
import MemoryForm from "./memory-form";
import MemoryHeader from "./memory-header";
import { useMemoryState } from "./memory-provider";

const TABS = ["Active", "Needs check", "Archived", "Conflicts"] as const;
type Tab = (typeof TABS)[number];
const STATUS_OF: Record<Exclude<Tab, "Conflicts">, Memory["status"]> = {
  Active: "active",
  "Needs check": "needs_check",
  Archived: "archived",
};
const PAGE = 20; // memories shown before "Show more"

const EMPTY_TEXT: Record<Tab, string> = {
  Active: "Nothing is remembered yet. Chat as usual and useful facts are saved, or add one yourself.",
  "Needs check": "Nothing needs a check right now. Old memories show up here when they should be confirmed.",
  Archived: "No archived memories. Archive a memory to stop Synoras from using it, without deleting it.",
  Conflicts: "No conflicts. Nothing you said clashes with what is remembered.",
};

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export default function MemoryPage() {
  const { summary, refreshSummary } = useMemoryState();
  const [memories, setMemories] = useState<Memory[] | null>(null);
  const [conflicts, setConflicts] = useState<MemoryConflict[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("Active");
  const [search, setSearch] = useState("");
  const [type, setType] = useState<MemoryType | "all">("all");
  const [category, setCategory] = useState("all");
  const [shown, setShown] = useState(PAGE);
  const [adding, setAdding] = useState(false);
  const [history, setHistory] = useState<Memory | null>(null);
  const [message, setMessage] = useState<string | null>(null); // what the last action did
  const [editId, setEditId] = useState<number | null>(null); // /memory?edit=12 opens that memory for editing
  const editHandled = useRef(false);

  const load = useCallback(async () => {
    try {
      const [list, pending] = await Promise.all([listMemories(), listConflicts()]);
      setMemories(list);
      setConflicts(pending);
      // A link from the chat ("Not relevant or wrong?") opens one memory for editing, once.
      if (!editHandled.current) {
        editHandled.current = true;
        const wanted = Number(new URLSearchParams(window.location.search).get("edit"));
        if (wanted) {
          const found = list.find((m) => m.memory_id === wanted);
          if (found) {
            setTab(found.status === "needs_check" ? "Needs check" : found.status === "archived" ? "Archived" : "Active");
            setEditId(found.memory_id);
            setShown(200);
            setTimeout(() => document.getElementById(`memory-${found.memory_id}`)?.scrollIntoView({ block: "center" }), 150);
          } else {
            setMessage("That memory does not exist any more.");
          }
        }
      }
      setLoadError(null);
      void refreshSummary();
    } catch (error) {
      setLoadError(messageOf(error));
    }
  }, [refreshSummary]);
  useLoad(load);

  // A link such as /memory?tab=conflicts opens that tab.
  const openRequestedTab = useCallback(() => {
    const wanted = new URLSearchParams(window.location.search).get("tab")?.toLowerCase();
    const found = TABS.find((name) => name.toLowerCase().replace(" ", "-") === wanted || name.toLowerCase() === wanted);
    if (found) setTab(found);
  }, []);
  useLoad(openRequestedTab);

  const categories = useMemo(
    () => [...new Set((memories ?? []).map((m) => m.category))].sort((a, b) => a.localeCompare(b)),
    [memories],
  );

  const filtered = useMemo(() => {
    if (!memories || tab === "Conflicts") return [];
    const words = search.trim().toLowerCase();
    return memories.filter(
      (m) =>
        m.status === STATUS_OF[tab] &&
        (type === "all" || m.type === type) &&
        (category === "all" || m.category === category) &&
        (!words || m.text.toLowerCase().includes(words) || m.category.toLowerCase().includes(words)),
    );
  }, [memories, tab, search, type, category]);

  const filtering = search.trim() !== "" || type !== "all" || category !== "all";

  function replace(memory: Memory, text: string) {
    setMemories((old) => (old ? old.map((m) => (m.memory_id === memory.memory_id ? memory : m)) : old));
    setMessage(text);
    void refreshSummary();
  }
  function remove(memoryId: number, text: string) {
    setMemories((old) => (old ? old.filter((m) => m.memory_id !== memoryId) : old));
    setMessage(text);
    void refreshSummary();
    void listConflicts().then(setConflicts).catch(() => undefined); // its conflicts went with it
  }

  function switchTab(next: Tab) {
    setTab(next);
    setShown(PAGE);
    setMessage(null);
  }
  function tabKeys(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const step = event.key === "ArrowRight" ? 1 : -1;
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length];
    switchTab(next);
    document.getElementById(`memory-tab-${next}`)?.focus();
  }

  const pendingCount = summary?.pending_conflicts ?? conflicts?.length ?? 0;

  let body;
  if (loadError) {
    body = (
      <div role="alert" className="rounded-card border border-danger-line bg-danger-soft p-4 text-danger">
        <p>{loadError}</p>
        <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-3")}>
          Try again
        </button>
      </div>
    );
  } else if (!memories || !conflicts) {
    body = (
      <p role="status" className="text-ink-muted">
        Loading your memories...
      </p>
    );
  } else if (tab === "Conflicts") {
    body = (
      <ConflictsTab
        conflicts={conflicts}
        empty={<Empty text={EMPTY_TEXT.Conflicts} />}
        onLater={() => switchTab("Active")}
        onResolved={() => {
          void load();
        }}
      />
    );
  } else if (filtered.length === 0) {
    body = filtering ? (
      <div className="py-8 text-center">
        <p className="text-ink-muted">No memories match your search or filters.</p>
        <button
          type="button"
          onClick={() => {
            setSearch("");
            setType("all");
            setCategory("all");
          }}
          className={buttonClass("secondary", "mt-3")}
        >
          Clear search and filters
        </button>
      </div>
    ) : (
      <Empty text={EMPTY_TEXT[tab]} />
    );
  } else {
    body = (
      <>
        <ul className="divide-y divide-line rounded-card border border-line bg-raised">
          {filtered.slice(0, shown).map((memory) => (
            <li key={memory.memory_id}>
              <MemoryCard memory={memory} startEditing={memory.memory_id === editId} onChanged={replace} onDeleted={remove} onHistory={setHistory} />
            </li>
          ))}
        </ul>
        {filtered.length > shown && (
          <div className="mt-4 text-center">
            <button type="button" onClick={() => setShown(shown + PAGE)} className={buttonClass("secondary")}>
              Show more ({filtered.length - shown} more)
            </button>
          </div>
        )}
      </>
    );
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-5 sm:px-6">
      <MemoryHeader />

      {pendingCount > 0 && tab !== "Conflicts" && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-card border border-live bg-live-soft px-3 py-2">
          <AlertIcon className="size-5 shrink-0 text-ink" />
          <p className="min-w-0 flex-1 basis-56 text-sm text-ink">
            <strong>
              {pendingCount === 1 ? "1 update disagrees" : `${pendingCount} updates disagree`} with what is saved.
            </strong>{" "}
            Pick the right one.
          </p>
          <button type="button" onClick={() => switchTab("Conflicts")} className={buttonClass("secondary")}>
            Review
          </button>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label="Memory views" className="flex flex-wrap gap-0.5 rounded-control bg-sidebar p-1">
          {TABS.map((name) => (
            <button
              key={name}
              id={`memory-tab-${name}`}
              type="button"
              role="tab"
              aria-selected={tab === name}
              aria-controls="memory-tabpanel"
              tabIndex={tab === name ? 0 : -1}
              onKeyDown={tabKeys}
              onClick={() => switchTab(name)}
              className={`inline-flex min-h-10 items-center gap-2 rounded-lg px-3.5 text-sm ${
                tab === name ? "bg-raised font-semibold text-ink shadow-soft" : "text-ink-muted hover:bg-surface-hover"
              }`}
            >
              {name}
              {name === "Conflicts" && pendingCount > 0 && (
                <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-live px-1.5 text-xs font-semibold text-live-ink">
                  {pendingCount}
                  <span className="sr-only"> to review</span>
                </span>
              )}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => {
            setAdding(!adding);
            setMessage(null);
          }}
          aria-expanded={adding}
          className={buttonClass("primary")}
        >
          <PlusIcon className="size-4" />
          Add a memory
        </button>
      </div>

      {adding && (
        <div className="mt-4 rounded-card border border-line bg-raised p-4 shadow-soft">
          <h2 className="mb-3 text-base font-semibold text-ink">Add a memory</h2>
          <MemoryForm
            idPrefix="add"
            initial={{ text: "", type: "slow", category: "" }}
            submitLabel="Save memory"
            busyLabel="Saving..."
            onCancel={() => setAdding(false)}
            onSubmit={async (values) => {
              const saved = await addMemory({ ...values, category: values.category || "general" });
              setMemories((old) => (old ? [saved, ...old] : old));
              setAdding(false);
              switchTab("Active");
              setMessage("Saved. Synoras will use it in future answers.");
              void refreshSummary();
            }}
          />
        </div>
      )}

      {tab !== "Conflicts" && memories && (
        <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto_auto]">
          <div>
            <label htmlFor="memory-search" className="sr-only">
              Search memories
            </label>
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted" />
              <input
                id="memory-search"
                type="search"
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setShown(PAGE);
                }}
                placeholder="Search your memories"
                className="block h-10 w-full rounded-control border border-line-strong bg-raised pl-9 pr-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
              />
            </div>
          </div>
          <div>
            <label htmlFor="memory-type" className="sr-only">
              Filter by how long it lasts
            </label>
            <select
              id="memory-type"
              value={type}
              onChange={(event) => {
                setType(event.target.value as MemoryType | "all");
                setShown(PAGE);
              }}
              className="h-10 w-full rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
            >
              <option value="all">Any length of time</option>
              {TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {typeLabel(t.value)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="memory-category" className="sr-only">
              Filter by category
            </label>
            <select
              id="memory-category"
              value={category}
              onChange={(event) => {
                setCategory(event.target.value);
                setShown(PAGE);
              }}
              className="h-10 w-full rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
            >
              <option value="all">Any category</option>
              {categories.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      <div id="memory-tabpanel" role="tabpanel" aria-labelledby={`memory-tab-${tab}`} className="mt-4">
        <div aria-live="polite">
          {message && (
            <p className="mb-3 rounded-control border border-success-line bg-success-soft px-3 py-2 text-sm text-success">{message}</p>
          )}
        </div>
        {body}
      </div>

      {memories && <DangerZone total={memories.length} onDeleted={() => void load().then(() => setMessage(null))} />}

      {history && (
        <HistoryDialog
          memory={history}
          onClose={() => setHistory(null)}
          onRestored={(memory) => replace(memory, "Restored an older version.")}
        />
      )}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <div className="flex flex-col items-center py-10 text-center">
      <NoMemoriesArt className="h-24 w-auto" />
      <p className="mt-3 max-w-sm text-ink-muted">{text}</p>
    </div>
  );
}
