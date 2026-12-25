"use client";

// The sidebar (decisions A46), from top to bottom:
//   name, New chat, search (Ctrl K), the main sections (Chats, Knowledge Base, Memory, Projects)
//   Recent chats: pinned first, then by date                (scrolls)
//   your projects, which can be folded away                (stays in view)
//   the account menu with settings and Log out
// So the sections are always visible, however many chats there are.

import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";

import Avatar from "@/components/avatar";
import Companion from "@/components/mascot/companion";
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

// Pebble beside the account: it shows what the open chat is doing (thinking, saved, ...).
function SidebarCompanion(props: { className?: string; bubbleAt: "top" }) {
  const { mascot } = useChat();
  return <Companion size={36} state={mascot?.state} tier={mascot?.tier} {...props} />;
}

// The full sidebar. It is used twice: docked on the left (from 768 px wide) and in the phone drawer.
function SidebarContent({ topRight, onNavigate }: { topRight: ReactNode; onNavigate?: () => void }) {
  const { user, logout } = useShell();
  const { search, setSearch, newChat } = useChat();

  return (
    <>
      <div className="flex h-13 shrink-0 items-center justify-between px-2.5">
        <div className="flex items-center gap-2 pl-1.5">
          <Logo variant="mark" height={24} priority />
          <span className="font-display text-base font-bold text-ink">Synoras AI</span>
        </div>
        {topRight}
      </div>

      <div className="shrink-0 space-y-1 px-2.5 pb-2">
        <Link
          href="/chat"
          onClick={() => {
            newChat(); // a new personal chat: it leaves any project
            onNavigate?.();
          }}
          className={buttonClass("primary", "w-full !justify-start !px-3")}
        >
          <PlusIcon className="size-4" />
          New chat
        </Link>
        <div className="relative">
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted" />
          <input
            data-chat-search
            type="search"
            aria-label="Search chats"
            aria-keyshortcuts="Control+K Meta+K"
            placeholder="Search chats"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="peer h-10 w-full rounded-control border border-line-strong bg-raised pl-9 pr-14 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
          <kbd
            aria-hidden="true"
            className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 whitespace-nowrap font-mono text-[10.5px] text-ink-muted peer-[:not(:placeholder-shown)]:hidden [@media(hover:none)]:hidden"
          >
            Ctrl K
          </kbd>
        </div>
        <Nav onNavigate={onNavigate} />
      </div>

      <section aria-labelledby="recent-heading" className="flex min-h-40 flex-1 flex-col border-t border-line">
        <h2 id="recent-heading" className="sr-only">
          Recent chats
        </h2>
        <div data-scroll className="min-h-0 flex-1 overflow-y-auto px-2.5 pb-2">
          <ChatHistory onNavigate={onNavigate} />
        </div>
      </section>

      {/* On a low window the projects give up room first (they scroll), then the whole sidebar. */}
      <div className="max-h-[30%] min-h-12 shrink overflow-y-auto border-t border-line px-2 py-1">
        <ProjectsSection onNavigate={onNavigate} />
      </div>

      <div className="flex shrink-0 items-center gap-1 border-t border-line p-2">
        <div className="min-w-0 flex-1">
          <UserMenu name={user.name} email={user.email} onLogout={logout} onNavigate={onNavigate}>
            <Avatar name={user.name} />
          </UserMenu>
        </div>
        {/* on a phone the top bar has it, so the drawer does not show a second one */}
        <SidebarCompanion className="max-md:hidden" bubbleAt="top" />
      </div>
    </>
  );
}

// The search box exists in the docked sidebar and in the drawer: take the one that is visible.
function focusChatSearch() {
  [...document.querySelectorAll<HTMLInputElement>("[data-chat-search]")].find((box) => box.offsetParent !== null)?.focus();
}

export default function Sidebar() {
  const { user, logout, sidebarCollapsed, toggleSidebar, drawerOpen, openDrawer, closeDrawer } = useShell();
  const { newChat } = useChat();
  const closeButton = useRef<HTMLButtonElement>(null);
  const duration = useDuration(0.22); // 0 when the person asked for less motion
  // While the width changes, the content is clipped. At rest it is not, so that the tooltips and
  // the account menu of the narrow strip can stick out.
  const [resizing, setResizing] = useState(false);

  // Ctrl K (Cmd K on a Mac) goes to the chat search, opening the sidebar or the drawer first.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      if (!window.matchMedia("(min-width: 768px)").matches) openDrawer();
      else if (sidebarCollapsed) toggleSidebar();
      setTimeout(focusChatSearch, 300); // the sidebar needs a moment to appear
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openDrawer, sidebarCollapsed, toggleSidebar]);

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
      {/* Docked sidebar, from 768 px wide. One frame that changes its width, so the page follows it
          smoothly; the two contents (narrow strip of icons, full list) cross-fade inside it. */}
      <motion.aside
        initial={false}
        animate={{ width: sidebarCollapsed ? 64 : 260 }}
        transition={{ duration, ease: "easeInOut" }}
        onAnimationStart={() => setResizing(true)}
        onAnimationComplete={() => setResizing(false)}
        aria-label="Sidebar"
        className={`relative z-20 hidden shrink-0 border-r border-line bg-sidebar md:block ${resizing ? "overflow-hidden" : ""}`}
      >
        <AnimatePresence initial={false} mode="popLayout">
          {sidebarCollapsed ? (
            <motion.div
              key="collapsed"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration }}
              className="flex h-full w-16 flex-col items-center gap-1 py-3"
            >
            {/* One button: the logo, which turns into the expand icon when pointed at or focused. */}
            <Tooltip label="Expand sidebar">
              <button
                type="button"
                aria-label="Expand sidebar"
                onClick={toggleSidebar}
                className="group/logo grid size-10 shrink-0 place-items-center rounded-control hover:bg-surface-hover focus-visible:bg-surface-hover"
              >
                <span className="col-start-1 row-start-1 flex motion-safe:transition-opacity motion-safe:duration-150 group-hover/logo:opacity-0 group-focus-visible/logo:opacity-0">
                  <Logo variant="mark" height={24} priority />
                </span>
                <PanelLeftIcon className="col-start-1 row-start-1 size-5 text-ink opacity-0 motion-safe:transition-opacity motion-safe:duration-150 group-hover/logo:opacity-100 group-focus-visible/logo:opacity-100" />
              </button>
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
                  setTimeout(focusChatSearch, 300);
                }}
              >
                <SearchIcon />
              </IconButton>
            </Tooltip>
            <div className="mt-1 border-t border-line pt-2">
              <Nav compact />
            </div>
            <div className="mt-auto flex w-full flex-col items-center gap-2">
              <SidebarCompanion bubbleAt="top" />
              <UserMenu name={user.name} email={user.email} onLogout={logout} compact>
                <Avatar name={user.name} />
              </UserMenu>
            </div>
            </motion.div>
          ) : (
            <motion.div
              key="full"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration }}
              className="flex h-full w-65 flex-col overflow-y-auto"
            >
              <SidebarContent
                topRight={
                  <IconButton label="Collapse sidebar" onClick={toggleSidebar}>
                    <PanelLeftIcon />
                  </IconButton>
                }
              />
            </motion.div>
          )}
        </AnimatePresence>
      </motion.aside>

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
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration, ease: "easeOut" }}
              aria-label="Sidebar"
              className="absolute inset-y-0 left-0 flex w-[min(20rem,88vw)] flex-col overflow-y-auto border-r border-line bg-sidebar shadow-soft"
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
