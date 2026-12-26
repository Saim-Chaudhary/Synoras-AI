"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useChat } from "@/components/chat/chat-provider";
import IconButton from "@/components/icon-button";
import { MenuIcon, PanelRightIcon } from "@/components/icons";

import { useShell } from "./shell-context";
import Companion from "@/components/mascot/companion";
import ThemeToggle from "./theme-toggle";

// What the bar says outside the chat screens (the chat shows its own title).
function pageTitle(pathname: string): string {
  if (pathname === "/projects/new") return "New project";
  if (pathname === "/knowledge") return "Knowledge Base";
  if (pathname === "/memory") return "Memory";
  if (pathname === "/account") return "Account";
  if (pathname === "/routing") return "Routing log";
  if (pathname.startsWith("/admin")) return "Admin";
  return "Projects";
}

// The bar above the chat: the menu button (phones only) and the chat title on the left, the
// theme and side panel buttons on the right.
export default function Topbar() {
  const { panelOpen, togglePanel, drawerOpen, openDrawer } = useShell();
  const { title: chatTitle, project: chatProject, messages, mascot } = useChat();
  const pathname = usePathname();
  const inChat = pathname.startsWith("/chat");
  const title = inChat ? chatTitle : pageTitle(pathname);
  const Heading = inChat && messages.length > 0 ? "h1" : "p";
  const project = inChat ? chatProject : null;
  const bare = inChat && messages.length === 0; // the greeting screen has no line under the bar

  return (
    <header
      className={`flex h-13 shrink-0 items-center justify-between gap-2 border-b px-2 sm:px-4 ${bare ? "border-transparent" : "border-line"}`}
    >
      <div className="flex min-w-0 items-center gap-1">
        <div className="md:hidden">
          <IconButton label="Open menu" expanded={drawerOpen} onClick={openDrawer}>
            <MenuIcon />
          </IconButton>
        </div>
        {/* In a project chat the header names the project, and the name links back to it. */}
        {project && (
          <>
            <Link
              href={`/projects/${project.project_id}`}
              className="max-w-[7rem] shrink-0 truncate sm:max-w-[14rem] rounded-control px-2 py-2 text-sm text-ink-muted hover:text-ink md:px-1"
            >
              {project.title}
            </Link>
            <span aria-hidden="true" className="text-ink-faint">
              /
            </span>
          </>
        )}
        {/* In a chat with messages the title is the page's heading (the other pages have their own). */}
        <Heading className="truncate px-2 font-sans text-sm font-semibold tracking-normal text-ink md:px-1">{title}</Heading>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        <Companion size={32} state={mascot?.state} tier={mascot?.tier} bubbleAt="left" className="md:hidden" />
        <ThemeToggle />
        <IconButton
          label={panelOpen ? "Close side panel" : "Open side panel"}
          pressed={panelOpen}
          onClick={togglePanel}
        >
          <PanelRightIcon />
        </IconButton>
      </div>
    </header>
  );
}
