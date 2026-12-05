"use client";

// The sidebar link to the personal knowledge base (/knowledge).

import Link from "next/link";
import { usePathname } from "next/navigation";

import { FolderIcon } from "@/components/icons";

export default function KnowledgeLink({ onNavigate }: { onNavigate?: () => void }) {
  const active = usePathname() === "/knowledge";
  return (
    <div className={`relative mt-4 rounded-control ${active ? "bg-live-soft" : "hover:bg-surface-hover"}`}>
      {active && <span aria-hidden="true" className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-live" />}
      <Link
        href="/knowledge"
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className="flex min-h-10 items-center gap-2 py-2 pl-4 pr-2 text-sm text-ink"
      >
        <FolderIcon className="size-4 shrink-0 text-ink-muted" />
        Knowledge Base
      </Link>
    </div>
  );
}
