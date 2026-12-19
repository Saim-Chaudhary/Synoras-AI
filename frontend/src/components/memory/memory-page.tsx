"use client";

// The page /memory: a short summary, then everything Synoras remembers, in tabs (Active, Needs
// check, Archived, Conflicts), with search, filters and sorting, grouped by category or as one
// list, select mode, add, edit, history and the danger zone (decisions A58, A71). The server
// does the searching and filtering, and lists are loaded 25 at a time.

import { PageFrame } from "@/components/page/page-frame";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { AlertIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { NoMemoriesArt } from "@/components/illustrations/empty-states";
import { ApiError } from "@/lib/api";
import {
  addMemory,
  bulkMemories,
  getMemory,
  listCategories,
  listConflicts,
  typeLabel,
  TYPES,
  type CategoryCount,
  type Memory,
  type MemoryConflict,
  type MemorySort,
  type MemoryType,
} from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

import ConflictsTab from "./conflicts-tab";
import DangerZone from "./danger-zone";
import HistoryDialog from "./history-dialog";
import MemoryForm from "./memory-form";
import MemoryHeader from "./memory-header";
import MemoryList from "./memory-list";
import { useMemoryState } from "./memory-provider";
import MemoryRow, { GroupHeader, type RowActions } from "./memory-row";
import SummaryCard from "./summary-card";

const TABS = ["Active", "Needs check", "Archived", "Conflicts"] as const;
type Tab = (typeof TABS)[number];
const STATUS_OF: Record<Exclude<Tab, "Conflicts">, Memory["status"]> = {
  Active: "active",
  "Needs check": "needs_check",
  Archived: "archived",
};
const SORTS: { value: MemorySort; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "attention", label: "Needs attention first" },
];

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
  const { summary, enabled, refreshSummary } = useMemoryState();
  const [version, setVersion] = useState(0); // goes up after anything changes: everything reloads
  const [categories, setCategories] = useState<CategoryCount[] | null>(null); // of this tab, under the filters
  const [allCategories, setAllCategories] = useState<string[]>([]); // for the category filter
  const [conflicts, setConflicts] = useState<MemoryConflict[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("Active");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState(""); // the search, a moment after typing stopped
  const [type, setType] = useState<MemoryType | "all">("all");
  const [category, setCategory] = useState("all");
  const [sort, setSort] = useState<MemorySort>("newest");
  const [grouped, setGrouped] = useState(true);
  const [toggled, setToggled] = useState<Record<string, boolean>>({}); // groups opened or closed by hand
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set<number>());
  const [bulk, setBulk] = useState<"archive" | "delete" | null>(null); // waiting for "are you sure?"
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [history, setHistory] = useState<Memory | null>(null);
  const [message, setMessage] = useState<string | null>(null); // what the last action did
  const [focused, setFocused] = useState<Memory | null>(null); // /memory?edit=12 opens that memory
  const focusedId = useRef<number | null>(null);
  const messageBox = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 250);
    return () => clearTimeout(timer);
  }, [search]);

  const status = tab === "Conflicts" ? undefined : STATUS_OF[tab];
  const typeFilter = type === "all" ? undefined : type;

  const load = useCallback(async () => {
    void version;
    if (!status) return;
    try {
      const [counted, every, pending] = await Promise.all([
        listCategories({ status, type: typeFilter, search: query }),
        listCategories({ status }),
        listConflicts(),
      ]);
      setCategories(counted);
      setAllCategories(every.map((c) => c.category));
      setConflicts(pending);
      setLoadError(null);
    } catch (error) {
      setLoadError(messageOf(error));
    }
  }, [status, typeFilter, query, version]);
  useLoad(load);

  // The memory a chat linked to is asked for on its own, and again after a change.
  const loadFocused = useCallback(async () => {
    void version;
    if (focusedId.current === null) {
      const wanted = Number(new URLSearchParams(window.location.search).get("edit"));
      focusedId.current = wanted || 0;
    }
    if (!focusedId.current) return;
    try {
      const found = await getMemory(focusedId.current);
      setFocused(found);
    } catch (error) {
      setFocused(null);
      if (error instanceof ApiError && error.status === 404 && version === 0) setMessage("That memory does not exist any more.");
    }
  }, [version]);
  useLoad(loadFocused);

  // A link such as /memory?tab=conflicts opens that tab.
  const openRequestedTab = useCallback(() => {
    const wanted = new URLSearchParams(window.location.search).get("tab")?.toLowerCase();
    const found = TABS.find((name) => name.toLowerCase().replace(" ", "-") === wanted || name.toLowerCase() === wanted);
    if (found) setTab(found);
  }, []);
  useLoad(openRequestedTab);

  function changed(text: string) {
    setMessage(text);
    setVersion((n) => n + 1);
    void refreshSummary();
    setTimeout(() => messageBox.current?.focus(), 0); // the row may be gone: keep the keyboard here
  }

  function clearSelection() {
    setSelected(new Set<number>());
    setBulk(null);
    setBulkError(null);
  }
  function select(memoryId: number, on: boolean) {
    setSelected((old) => {
      const next = new Set(old);
      if (on) next.add(memoryId);
      else next.delete(memoryId);
      return next;
    });
  }
  async function runBulk(action: "archive" | "delete") {
    setBulkBusy(true);
    setBulkError(null);
    try {
      const { done } = await bulkMemories([...selected], action);
      clearSelection();
      setSelecting(false);
      changed(`${action === "delete" ? "Deleted" : "Archived"} ${done} ${done === 1 ? "memory" : "memories"}.`);
    } catch (error) {
      setBulkError(messageOf(error));
    } finally {
      setBulkBusy(false);
    }
  }

  const rowActions: RowActions = { selecting, selected, onSelect: select, onChanged: changed, onHistory: setHistory };
  const filtering = search.trim() !== "" || type !== "all" || category !== "all";
  const groups = (categories ?? []).filter((c) => category === "all" || c.category === category);
  const total = groups.reduce((sum, c) => sum + c.count, 0);
  const everything = summary ? summary.active + summary.needs_check + summary.archived : 0;

  function switchTab(next: Tab) {
    setTab(next);
    setMessage(null);
    setCategories(null);
    setCategory("all");
    clearSelection();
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
  } else if (tab === "Conflicts" && conflicts) {
    body = (
      <ConflictsTab
        conflicts={conflicts}
        empty={<Empty text={EMPTY_TEXT.Conflicts} />}
        onLater={() => switchTab("Active")}
        onResolved={() => changed("")}
      />
    );
  } else if (!categories || tab === "Conflicts") {
    body = (
      <p role="status" className="text-ink-muted">
        Loading your memories...
      </p>
    );
  } else if (total === 0) {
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
    const filters = { status, type: typeFilter, search: query };
    const key = `${status}|${type}|${query}|${category}|${sort}`;
    body = grouped ? (
      <div className="space-y-2">
        {groups.map((group, index) => {
          // Closed by default except the first, so the page stays short; a search opens them all.
          const open = toggled[group.category] ?? (index === 0 || query !== "" || category !== "all");
          return (
            <div key={group.category} className="memory-box">
              <GroupHeader
                name={group.category}
                count={group.count}
                open={open}
                onToggle={() => setToggled((old) => ({ ...old, [group.category]: !open }))}
              />
              {open && (
                <div className="border-t border-line">
                  <MemoryList
                    key={key}
                    filters={{ ...filters, category: group.category }}
                    sort={sort}
                    total={group.count}
                    version={version}
                    hiddenId={focused?.memory_id}
                    {...rowActions}
                  />
                </div>
              )}
            </div>
          );
        })}
      </div>
    ) : (
      <div className="memory-box">
        <MemoryList
          key={key}
          filters={{ ...filters, category: category === "all" ? undefined : category }}
          sort={sort}
          total={total}
          version={version}
          hiddenId={focused?.memory_id}
          {...rowActions}
        />
      </div>
    );
  }

  return (
    <PageFrame>
      <MemoryHeader />

      {/* At the top, so a link from a chat shows its memory without scrolling. */}
      {focused && (
        <div className="memory-box mt-4">
          <div className="flex items-center justify-between gap-2 px-4 pt-2">
            <h2 className="text-sm font-semibold text-ink">Opened from a chat</h2>
            <button
              type="button"
              onClick={() => {
                focusedId.current = 0;
                setFocused(null);
              }}
              className={buttonClass("quiet")}
            >
              Close
            </button>
          </div>
          <ul>
            <MemoryRow key={focused.memory_id} memory={focused} startEditing {...rowActions} />
          </ul>
        </div>
      )}
      <SummaryCard version={version} enabled={enabled} />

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

      <div className="mt-8 flex flex-wrap items-end justify-between gap-x-3 gap-y-2 border-b border-line">
        <div role="tablist" aria-label="Memory views" className="-mb-px flex flex-wrap sm:gap-1">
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
              className={`inline-flex min-h-11 items-center gap-2 border-b-2 px-2.5 text-sm sm:px-3.5 ${
                tab === name ? "border-accent font-semibold text-accent" : "border-transparent text-ink-muted hover:text-ink"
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
          className={buttonClass("primary", "mb-2")}
        >
          <PlusIcon className="size-4" />
          Add a memory
        </button>
      </div>

      {adding && (
        <div className="mt-4 rounded-card border border-line bg-sidebar p-5">
          <h2 className="mb-3 text-base font-semibold text-ink">Add a memory</h2>
          <MemoryForm
            idPrefix="add"
            initial={{ text: "", type: "slow", category: "" }}
            submitLabel="Save memory"
            busyLabel="Saving..."
            onCancel={() => setAdding(false)}
            onSubmit={async (values) => {
              await addMemory({ ...values, category: values.category || "general" });
              setAdding(false);
              switchTab("Active");
              changed("Saved. Synoras will use it in future answers.");
            }}
          />
        </div>
      )}

      {tab !== "Conflicts" && (
        <div className="mt-5 grid gap-3 sm:grid-cols-[1fr_auto_auto]">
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
                  clearSelection();
                }}
                maxLength={200}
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
                clearSelection();
              }}
              className="memory-select"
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
                clearSelection();
              }}
              className="memory-select"
            >
              <option value="all">Any category</option>
              {allCategories.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {tab !== "Conflicts" && (
        <div className="memory-toolbar">
          <div role="group" aria-label="View" className="flex gap-0.5 rounded-control bg-sidebar p-1">
            {[true, false].map((value) => (
              <button
                key={String(value)}
                type="button"
                aria-pressed={grouped === value}
                onClick={() => {
                  setGrouped(value);
                  clearSelection();
                }}
                className={`min-h-10 rounded-lg px-3 text-sm ${
                  grouped === value ? "bg-raised font-semibold text-ink shadow-soft" : "text-ink-muted hover:bg-surface-hover"
                }`}
              >
                {value ? "By category" : "One list"}
              </button>
            ))}
          </div>
          <label htmlFor="memory-sort" className="sr-only">
            Sort
          </label>
          <select id="memory-sort" value={sort} onChange={(event) => setSort(event.target.value as MemorySort)} className="memory-select !w-auto">
            {SORTS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            aria-pressed={selecting}
            onClick={() => {
              setSelecting(!selecting);
              clearSelection();
            }}
            className={buttonClass("secondary", "ml-auto")}
          >
            {selecting ? "Done" : "Select"}
          </button>
        </div>
      )}

      {tab !== "Conflicts" && selecting && (
        <div className="mt-3">
          {bulk === null ? (
            <div className="flex flex-wrap items-center gap-2 rounded-card border border-line bg-surface px-3 py-2">
              <p aria-live="polite" className="mr-auto text-sm text-ink">
                {selected.size} selected
              </p>
              {tab !== "Archived" && (
                <button type="button" disabled={selected.size === 0} onClick={() => setBulk("archive")} className={buttonClass("secondary")}>
                  Archive selected
                </button>
              )}
              <button
                type="button"
                disabled={selected.size === 0}
                onClick={() => setBulk("delete")}
                className={buttonClass("secondary", "!border-danger-line !text-danger")}
              >
                Delete selected
              </button>
            </div>
          ) : (
            <ConfirmBox
              title={`${bulk === "delete" ? "Delete" : "Archive"} ${selected.size} ${selected.size === 1 ? "memory" : "memories"}?`}
              detail={bulk === "delete" ? "They are removed for good, with their histories." : "They are no longer used or checked. You can make them active again."}
              confirmLabel={bulk === "delete" ? "Delete" : "Archive"}
              busyLabel={bulk === "delete" ? "Deleting..." : "Archiving..."}
              safe={bulk === "archive"}
              busy={bulkBusy}
              error={bulkError}
              onCancel={() => {
                setBulk(null);
                setBulkError(null);
              }}
              onConfirm={() => void runBulk(bulk)}
            />
          )}
        </div>
      )}

      <div id="memory-tabpanel" role="tabpanel" aria-labelledby={`memory-tab-${tab}`} className="mt-4">
        <div aria-live="polite">
          {message && (
            <p ref={messageBox} tabIndex={-1} className="mb-3 rounded-control border border-success-line bg-success-soft px-3 py-2 text-sm text-success">
              {message}
            </p>
          )}
        </div>
        {body}
      </div>

      <DangerZone total={everything} onDeleted={() => changed("")} />

      {history && (
        <HistoryDialog
          memory={history}
          onClose={() => setHistory(null)}
          onRestored={() => changed("Restored an older version.")}
        />
      )}
    </PageFrame>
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
