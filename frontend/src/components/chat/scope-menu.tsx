"use client";

// The menu beside the message box that says which documents answers come from. It is our own menu
// (not a <select>) so that its list looks like the rest of the app. It therefore does the keyboard
// work itself: arrows, Home and End move, Enter chooses, Escape closes, Tab leaves.
// "Selected documents" opens a checklist inside the same menu.

import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { ArrowLeftIcon, CheckIcon, ChevronDownIcon, ChevronRightIcon, FileIcon } from "@/components/icons";
import { listCollections, type CollectionSummary } from "@/lib/collections";
import { listDocuments, type KnowledgeDocument } from "@/lib/documents";
import { useDismiss } from "@/lib/use-dismiss";
import { useLoad } from "@/lib/use-load";

import type { Scope } from "./use-scope";

type Props = {
  scope: Scope;
  onScope: (scope: Scope) => void;
  refreshKey: number; // changes when an attached file was added
  inProject: boolean; // a chat of a project can read that project's documents
};

const ITEM = "flex min-h-10 w-full items-center gap-2 rounded-control px-2 text-left text-sm text-ink hover:bg-surface-hover";

// One row of the menu: a tick in front when it is the current choice (or a ticked document).
function Row({
  role,
  checked,
  onClick,
  children,
}: {
  role: "menuitemradio" | "menuitemcheckbox";
  checked: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" role={role} aria-checked={checked} tabIndex={-1} onClick={onClick} className={ITEM}>
      <span className="flex size-4 shrink-0 items-center justify-center">
        {checked && <CheckIcon className="size-4 text-accent" />}
      </span>
      {children}
    </button>
  );
}

export default function ScopeMenu({ scope, onScope, refreshKey, inProject }: Props) {
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"scopes" | "documents">("scopes");
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, box, trigger);

  const load = useCallback(async () => {
    void refreshKey;
    try {
      const [groups, list] = await Promise.all([listCollections(), listDocuments()]);
      setCollections(groups.collections);
      setDocuments(list);
    } catch {
      // the menu still offers Off and All; sending will report a real problem
    }
  }, [refreshKey]);
  useLoad(load);

  // Opening the menu (or changing its page) puts the focus on the ticked row, or on the first one.
  useEffect(() => {
    if (!open) return;
    const ticked = view === "scopes" ? menu.current?.querySelector<HTMLElement>('[aria-checked="true"]') : null;
    (ticked ?? menu.current?.querySelector<HTMLElement>('[role^="menuitem"]'))?.focus();
  }, [open, view]);

  const chosen = scope.mode === "documents" ? scope.documentIds : [];
  const picked = scope.mode === "collection" ? collections.find((c) => c.collection_id === scope.collectionId) : undefined;
  const missing = scope.mode === "collection" && documents !== null && !picked;
  const selectedText = `Selected documents${chosen.length ? ` (${chosen.length})` : ""}`;
  const label =
    scope.mode === "off"
      ? "No documents"
      : scope.mode === "project"
        ? "Project documents"
        : scope.mode === "all"
        ? inProject ? "All my documents" : "All documents"
        : scope.mode === "collection"
          ? (picked?.name ?? (missing ? "Deleted collection" : "Collection"))
          : selectedText;

  function openMenu() {
    void load();
    setView("scopes");
    setOpen(true);
  }

  function finish() {
    setOpen(false);
    trigger.current?.focus();
  }

  function choose(next: Scope) {
    onScope(next);
    finish();
  }

  function openDocuments() {
    if (scope.mode !== "documents") onScope({ mode: "documents", documentIds: [] });
    setView("documents");
  }

  function toggle(documentId: number) {
    const next = chosen.includes(documentId) ? chosen.filter((id) => id !== documentId) : [...chosen, documentId];
    onScope({ mode: "documents", documentIds: next });
  }

  function onMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Tab") return finish(); // the browser then moves on from the button
    if (event.key === "ArrowLeft" && view === "documents") return setView("scopes");
    const items = [...(menu.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? [])];
    const at = items.indexOf(document.activeElement as HTMLElement);
    const to: Record<string, number> = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 };
    if (!(event.key in to)) return;
    event.preventDefault();
    items[(to[event.key] + items.length) % items.length]?.focus();
  }

  return (
    <div ref={box} className="relative flex min-w-0 items-center">
      <button
        ref={trigger}
        type="button"
        aria-label={`Answer from: ${label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => (open ? close() : openMenu())}
        onKeyDown={(event) => {
          if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
          event.preventDefault();
          openMenu();
        }}
        className={`inline-flex min-h-10 min-w-0 max-w-[14rem] items-center gap-1.5 rounded-full border px-2.5 text-sm font-medium text-ink sm:gap-2 sm:px-3 ${
          scope.mode === "off" ? "border-line bg-raised hover:bg-surface-hover" : "border-transparent bg-accent-soft"
        }`}
      >
        {/* no room on a phone beside the Task and Web buttons */}
        <FileIcon className="size-4 shrink-0 text-ink-muted max-sm:hidden" />
        <span className="truncate">{label}</span>
        <ChevronDownIcon className="size-4 shrink-0 text-ink-muted" />
      </button>

      {open && (
        <div
          ref={menu}
          role="menu"
          aria-label={view === "scopes" ? "Answer from" : "Documents to answer from"}
          onKeyDown={onMenuKeyDown}
          className="absolute bottom-full left-0 z-20 mb-2 max-h-64 w-64 max-w-[75vw] overflow-y-auto rounded-card border border-line bg-raised p-1.5 shadow-soft"
        >
          {view === "scopes" ? (
            <>
              <Row role="menuitemradio" checked={scope.mode === "off"} onClick={() => choose({ mode: "off" })}>
                No documents
              </Row>
              {inProject && (
                <Row role="menuitemradio" checked={scope.mode === "project"} onClick={() => choose({ mode: "project" })}>
                  This project&apos;s documents
                </Row>
              )}
              <Row role="menuitemradio" checked={scope.mode === "all"} onClick={() => choose({ mode: "all" })}>
                {inProject ? "All my documents" : "All documents"}
              </Row>
              {(collections.length > 0 || missing) && (
                <div role="group" aria-label="Collections">
                  <p aria-hidden="true" className="px-2 pb-1 pt-2 text-xs font-semibold text-ink-muted">
                    Collections
                  </p>
                  {collections.map((c) => (
                    <Row
                      key={c.collection_id}
                      role="menuitemradio"
                      checked={scope.mode === "collection" && scope.collectionId === c.collection_id}
                      onClick={() => choose({ mode: "collection", collectionId: c.collection_id })}
                    >
                      <span className="truncate">{c.name}</span>
                    </Row>
                  ))}
                  {missing && (
                    <Row role="menuitemradio" checked onClick={finish}>
                      Deleted collection
                    </Row>
                  )}
                </div>
              )}
              <div role="separator" className="my-1 border-t border-line" />
              <Row role="menuitemradio" checked={scope.mode === "documents"} onClick={openDocuments}>
                <span className="flex-1">{selectedText}</span>
                <ChevronRightIcon className="size-4 shrink-0 text-ink-muted" />
              </Row>
            </>
          ) : (
            <>
              <button type="button" role="menuitem" tabIndex={-1} onClick={() => setView("scopes")} className={`${ITEM} font-semibold`}>
                <ArrowLeftIcon className="size-4 shrink-0 text-ink-muted" />
                Back
              </button>
              <div role="separator" className="my-1 border-t border-line" />
              {documents?.length === 0 && <p className="p-2 text-sm text-ink-muted">You have no documents yet.</p>}
              {documents?.map((d) => (
                <Row key={d.document_id} role="menuitemcheckbox" checked={chosen.includes(d.document_id)} onClick={() => toggle(d.document_id)}>
                  <span className="truncate">{d.file_name}</span>
                </Row>
              ))}
              <button type="button" role="menuitem" tabIndex={-1} onClick={finish} className={`${ITEM} justify-center text-ink-muted`}>
                Done
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
