"use client";

// The frame of the admin pages. Anyone else gets a "403" page. Hiding the pages here is only for
// convenience: every admin request is checked again by the server.

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useShell } from "@/components/app-shell/shell-context";
import { buttonClass } from "@/components/button";
import { PageFrame, PageHeader } from "@/components/page/page-frame";

const TABS = [
  { href: "/admin", label: "Users" },
  { href: "/admin/system", label: "System" },
];

export default function AdminShell({ children }: { children: ReactNode }) {
  const { user } = useShell();
  const pathname = usePathname();

  if (user.role !== "Administrator") {
    return (
      <div className="mx-auto w-full max-w-md px-4 py-16 text-center">
        <p className="font-display text-5xl font-bold text-ink-muted">403</p>
        <h1 className="mt-2 text-2xl font-bold text-ink">Administrators only</h1>
        <p className="mt-2 text-ink-muted">Your account does not have access to this page.</p>
        <Link href="/chat" className={buttonClass("secondary", "mt-6")}>
          Back to the chat
        </Link>
      </div>
    );
  }

  return (
    <PageFrame width="wide">
      <PageHeader title="Admin" description="Accounts and the health of the system. Nobody's chats, memories or documents can be read here." />
      <nav aria-label="Admin sections" className="mb-6 flex border-b border-line">
        {TABS.map((tab) => (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={pathname === tab.href ? "page" : undefined}
            className={`inline-flex min-h-11 items-center border-b-2 px-3 text-sm font-semibold ${
              pathname === tab.href ? "border-accent text-accent" : "border-transparent text-ink-muted hover:text-ink"
            }`}
          >
            {tab.label}
          </Link>
        ))}
      </nav>
      {children}
    </PageFrame>
  );
}
