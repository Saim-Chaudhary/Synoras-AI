"use client";

// The sidebar (decisions A46), from top to bottom:
//   name, New chat, the main sections (Chats, Knowledge Base, Memory, Projects)
//   Recent chats: search, pinned first, then by date       (scrolls)
//   your projects, which can be folded away                (stays in view)
//   the account menu with settings and Log out
// So the sections are always visible, however many chats there are.

import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";

import { buttonClass } from "@/components/button";
import { useChat } from "@/components/chat/chat-provider";
import IconButton, { ICON_BUTTON_CLASS } from "@/components/icon-button";
import { CloseIcon, PanelLeftIcon, PlusIcon, SearchIcon } from "@/components/icons";
import Logo from "@/components/logo";
import { useDuration } from "@/components/motion/safe-motion";

import ChatHistory from "./chat-history";
import Nav, { Tooltip } from "./nav";
import ProjectsSection from "./projects-section";
import { useShell } from "./shell-context";
import UserMenu from "./user-menu";

// The round badge with the first letter of the user's name.
function Avatar({ name }: { name: string }) {
  return (
    <span
      aria-hidden="true"
      className="flex size-8 shrink-0 items-center justify-center rounded-full bg-highlight-soft text-sm font-semibold text-ink"
    >
      {name.trim().charAt(0).toUpperCase()}
    </span>
  );
}

// The full sidebar. It is used twice: docked on the left (from 768 px wide) and in the phone drawer.
function SidebarContent({ topRight, onNavigate }: { topRight: ReactNode; onNavigate?: () => void }) {
  const { user, logout } = useShell();
  const { search, setSearch, newChat } = useChat();

  return (
    <>
      <div className="flex h-14 shrink-0 items-center justify-between px-2">
        <div className="flex items-center gap-2 pl-3">
          <Logo variant="mark" height={28} priority />
          <span className="font-semibold text-ink">Synoras AI</span>
        </div>
        {topRight}
      </div>

      <div className="shrink-0 space-y-2 px-2 pb-2">
        <Link
          href="/chat"
          onClick={() => {
            newChat(); // a new personal chat: it leaves any project
            onNavigate?.();
          }}
          className={buttonClass("primary", "w-full")}
        >
          <PlusIcon className="size-4" />
          New chat
        </Link>
        <Nav onNavigate={onNavigate} />
      </div>

      <section aria-labelledby="recent-heading" className="flex min-h-40 flex-1 flex-col border-t border-line">
        <h2 id="recent-heading" className="sr-only">
          Recent chats
        </h2>
        <div className="relative shrink-0 px-2 pt-2">
          <SearchIcon className="pointer-events-none absolute left-5 top-[calc(50%+4px)] size-4 -translate-y-1/2 text-ink-faint" />
          <input
            type="search"
            aria-label="Search chats"
            placeholder="Search chats"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="h-10 w-full rounded-control border border-line-strong bg-raised pl-9 pr-3 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-live/40"
          />
        </div>
        <div data-scroll className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
          <ChatHistory onNavigate={onNavigate} />
        </div>
      </section>

      {/* On a low window the projects give up room first (they scroll), then the whole sidebar. */}
      <div className="max-h-[30%] min-h-12 shrink overflow-y-auto border-t border-line px-2 py-1">
        <ProjectsSection onNavigate={onNavigate} />
      </div>

      <div className="shrink-0 border-t border-line p-2">
        <UserMenu name={user.name} email={user.email} onLogout={logout}>
          <Avatar name={user.name} />
        </UserMenu>
      </div>
    </>
  );
}

export default function Sidebar() {
  const { user, logout, sidebarCollapsed, toggleSidebar, drawerOpen, closeDrawer } = useShell();
  const { newChat } = useChat();
  const closeButton = useRef<HTMLButtonElement>(null);
  const duration = useDuration(0.18); // 0 when the person asked for less motion

  // The phone drawer: Escape closes it, the cursor starts on its close button, and goes back to
  // the button that opened it.
  useEffect(() => {
    if (!drawerOpen) return;
    const opener = document.activeElement as HTMLElement | null;
    closeButton.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && closeDrawer();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      opener?.focus();
    };
  }, [drawerOpen, closeDrawer]);

  return (
    <>
      {/* Docked sidebar, from 768 px wide. Collapsed: a narrow strip of icons with tooltips. */}
      <AnimatePresence initial={false} mode="wait">
        {sidebarCollapsed ? (
          <motion.aside
            key="collapsed"
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -10 }}
            transition={{ duration }}
            aria-label="Sidebar"
            className="relative z-20 hidden w-14 shrink-0 flex-col items-center gap-1 border-r border-line bg-sidebar py-3 md:flex"
          >
            <Logo variant="mark" height={28} priority />
            <Tooltip label="Expand sidebar">
              <IconButton label="Expand sidebar" onClick={toggleSidebar} noTitle>
                <PanelLeftIcon />
              </IconButton>
            </Tooltip>
            <Tooltip label="New chat">
              <Link href="/chat" onClick={newChat} aria-label="New chat" className={ICON_BUTTON_CLASS}>
                <PlusIcon />
              </Link>
            </Tooltip>
            <Tooltip label="Search chats">
              <IconButton
                label="Search chats"
                noTitle
                onClick={() => {
                  toggleSidebar();
                  setTimeout(() => document.querySelector<HTMLInputElement>('input[aria-label="Search chats"]')?.focus(), 300);
                }}
              >
                <SearchIcon />
              </IconButton>
            </Tooltip>
            <div className="mt-1 border-t border-line pt-2">
              <Nav compact />
            </div>
            <div className="mt-auto w-full">
              <UserMenu name={user.name} email={user.email} onLogout={logout} compact>
                <Avatar name={user.name} />
              </UserMenu>
            </div>
          </motion.aside>
        ) : (
          <motion.aside
            key="full"
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -10 }}
            transition={{ duration }}
            aria-label="Sidebar"
            className="hidden w-70 shrink-0 flex-col overflow-y-auto border-r border-line bg-sidebar md:flex"
          >
            <SidebarContent
              topRight={
                <IconButton label="Collapse sidebar" onClick={toggleSidebar}>
                  <PanelLeftIcon />
                </IconButton>
              }
            />
          </motion.aside>
        )}
      </AnimatePresence>

      {/* Phone drawer: the same sidebar, sliding in over the page. */}
      <AnimatePresence>
        {drawerOpen && (
          <motion.div
            key="drawer"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration }}
            className="fixed inset-0 z-40 md:hidden"
          >
            <div aria-hidden="true" className="absolute inset-0 bg-panel/60" onClick={closeDrawer} />
            <motion.aside
              initial={{ x: -32 }}
              animate={{ x: 0 }}
              exit={{ x: -32 }}
              transition={{ duration }}
              aria-label="Sidebar"
              className="absolute inset-y-0 left-0 flex w-[min(20rem,88vw)] flex-col overflow-y-auto border-r border-line bg-sidebar shadow-xl"
            >
              <SidebarContent
                onNavigate={closeDrawer}
                topRight={
                  <button
                    ref={closeButton}
                    type="button"
                    aria-label="Close menu"
                    title="Close menu"
                    onClick={closeDrawer}
                    className={ICON_BUTTON_CLASS}
                  >
                    <CloseIcon />
                  </button>
                }
              />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
