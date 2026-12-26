"use client";

// The main sections of the app, at the top of the sidebar. One list serves the open sidebar, the
// narrow collapsed strip (icons with tooltips) and the phone drawer.

import { motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useId, type ReactNode } from "react";

import { BookIcon, ChartIcon, ChatIcon, FolderIcon, MemoryIcon, ShieldIcon } from "@/components/icons";
import { useShell } from "@/components/app-shell/shell-context";
import { useMemoryState } from "@/components/memory/memory-provider";
import { useDuration } from "@/components/motion/safe-motion";

// Admin is only listed for administrators (the server checks the role on every admin request).
const ITEMS = [
  { href: "/chat", label: "Chats", icon: ChatIcon, soon: false },
  { href: "/knowledge", label: "Knowledge Base", icon: BookIcon, soon: false },
  { href: "/memory", label: "Memory", icon: MemoryIcon, soon: false },
  { href: "/projects", label: "Projects", icon: FolderIcon, soon: false },
  { href: "/routing", label: "Routing log", icon: ChartIcon, soon: false },
];
const ADMIN_ITEM = { href: "/admin", label: "Admin", icon: ShieldIcon, soon: false };

// A label that appears beside an icon when it is pointed at or focused with the keyboard.
export function Tooltip({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="group/tip relative inline-flex">
      {children}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute left-full top-1/2 z-50 ml-2 hidden -translate-y-1/2 whitespace-nowrap rounded-control border border-line bg-raised px-2 py-1 text-xs text-ink shadow-soft group-focus-within/tip:block group-hover/tip:block"
      >
        {label}
      </span>
    </span>
  );
}

export default function Nav({ compact = false, onNavigate }: { compact?: boolean; onNavigate?: () => void }) {
  const pathname = usePathname();
  const { user } = useShell();
  const items = user.role === "Administrator" ? [...ITEMS, ADMIN_ITEM] : ITEMS;
  const { attention } = useMemoryState(); // conflicts to review plus memories that need a check
  const badgeFor = (href: string) => (href === "/memory" ? attention : 0);
  const duration = useDuration(0.2);
  const id = useId(); // the docked sidebar and the drawer each have their own highlight
  // The teal background of the current section: one element that slides to the new place.
  const highlight = (
    <motion.span aria-hidden="true" layoutId={`nav-${id}`} transition={{ duration }} className="absolute inset-0 rounded-control bg-accent-soft" />
  );
  return (
    <nav aria-label="Main">
      <ul className={compact ? "flex flex-col items-center gap-1" : "space-y-0.5"}>
        {items.map(({ href, label, icon: Icon, soon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          const badge = badgeFor(href);
          if (compact) {
            return (
              <li key={href}>
                <Tooltip label={soon ? `${label} (coming soon)` : label}>
                  <Link
                    href={href}
                    aria-label={badge > 0 ? `${label} (${badge} need attention)` : label}
                    aria-current={active ? "page" : undefined}
                    className={`relative inline-flex size-10 items-center justify-center rounded-control ${
                      active ? "text-accent" : "text-ink-muted hover:bg-surface-hover hover:text-ink"
                    }`}
                  >
                    {active && highlight}
                    <Icon className="relative size-5" />
                    {badge > 0 && (
                      <span
                        aria-hidden="true"
                        className="absolute right-0.5 top-0.5 inline-flex min-w-4 items-center justify-center rounded-full bg-live px-1 text-[10px] font-semibold leading-4 text-live-ink"
                      >
                        {badge > 9 ? "9+" : badge}
                      </span>
                    )}
                  </Link>
                </Tooltip>
              </li>
            );
          }
          return (
            <li key={href} className={`relative rounded-control ${active ? "" : "hover:bg-surface-hover"}`}>
              {active && highlight}
              <Link
                href={href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={`relative flex min-h-10 items-center gap-2.5 rounded-control px-3 text-sm ${active ? "font-semibold text-accent" : "text-ink"}`}
              >
                <Icon className={`size-4 shrink-0 ${active ? "text-accent" : "text-ink-muted"}`} />
                <span className="flex-1 truncate">{label}</span>
                {badge > 0 && (
                  <span className={`inline-flex min-w-5 items-center justify-center rounded-full px-1.5 text-xs font-semibold text-accent ${active ? "bg-raised" : "bg-accent-soft"}`}>
                    {badge}
                    <span className="sr-only"> need attention</span>
                  </span>
                )}
                {soon && <span className="text-xs text-ink-faint">coming soon</span>}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
