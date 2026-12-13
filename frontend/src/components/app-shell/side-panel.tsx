"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState, type KeyboardEvent } from "react";

import { useChat } from "@/components/chat/chat-provider";
import AnswerGraph from "@/components/graph/answer-graph";
import IconButton from "@/components/icon-button";
import { CloseIcon } from "@/components/icons";
import { NoMemoriesArt } from "@/components/illustrations/empty-states";
import { useDuration } from "@/components/motion/safe-motion";

import { useShell } from "./shell-context";

const TABS = [
  { id: "graph", name: "Knowledge graph" },
  { id: "memories", name: "Memories" },
] as const;

// The panel that opens beside the chat. From 980 px wide it sits next to the chat; on
// narrower screens it covers the right edge (with a shadow, like a drawer).
// The Knowledge graph tab lights up what the latest answer used (FR-28).
export default function SidePanel() {
  const { panelOpen, closePanel } = useShell();
  const { graphTrace, graphMessageId, messages, mascot } = useChat();
  // the picked answer, or the newest one from the knowledge base; none while one is being written
  const writing = messages.some((m) => m.pending);
  const latest = [...messages].reverse().find((m) => m.sender === "assistant");
  const answer = graphMessageId ?? (!writing && latest?.retrieval ? latest.id : null);
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("graph");
  const duration = useDuration(0.2); // 0 when the person asked for less motion

  function tabKeys(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const next = TABS[tab === TABS[0].id ? 1 : 0].id;
    setTab(next);
    document.getElementById(`panel-tab-${next}`)?.focus();
  }

  return (
    <AnimatePresence initial={false}>
      {panelOpen && (
        <motion.aside
          key="panel"
          initial={{ opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 24 }}
          transition={{ duration }}
          aria-label="Side panel"
          className="fixed inset-y-0 right-0 z-30 flex w-[min(18rem,100vw)] flex-col border-l border-line bg-canvas shadow-soft min-[980px]:static min-[980px]:z-auto min-[980px]:w-72 min-[980px]:shrink-0 min-[980px]:shadow-none"
        >
          <div className="flex h-13 shrink-0 items-center justify-between border-b border-line pl-4 pr-2">
            <h2 className="text-[15px] font-semibold text-ink">Side panel</h2>
            <IconButton label="Close side panel" onClick={closePanel}>
              <CloseIcon />
            </IconButton>
          </div>
          <div role="tablist" aria-label="Panel sections" className="flex gap-1 border-b border-line px-3 py-2">
            {TABS.map(({ id, name }) => (
              <button
                key={id}
                id={`panel-tab-${id}`}
                type="button"
                role="tab"
                aria-selected={tab === id}
                tabIndex={tab === id ? 0 : -1}
                onKeyDown={tabKeys}
                onClick={() => setTab(id)}
                className={`min-h-10 rounded-control px-3 text-sm ${
                  tab === id ? "bg-accent-soft font-semibold text-accent" : "text-ink-muted hover:bg-surface-hover"
                }`}
              >
                {name}
              </button>
            ))}
          </div>
          <div role="tabpanel" className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
            {tab === "graph" ? (
              <AnswerGraph
                messageId={answer}
                trace={graphTrace}
                mascot={mascot?.state === "thinking" ? "thinking" : "idle"}
              />
            ) : (
              <section aria-label="Memories" className="flex flex-col items-center gap-2 py-6 text-center">
                <NoMemoriesArt className="h-24 w-auto" />
                <p className="font-medium text-ink">No memories yet</p>
                <p className="text-sm text-ink-muted">What Synoras remembers about you will show here, with how sure it is.</p>
              </section>
            )}
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
