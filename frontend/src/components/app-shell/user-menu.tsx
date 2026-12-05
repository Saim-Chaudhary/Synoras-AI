"use client";

// The account row at the bottom of the sidebar. Pressing it opens a small menu with settings.

import { useState, type ReactNode } from "react";

import { useShowMascot } from "@/components/mascot/use-show-mascot";

export default function UserMenu({ name, email, children }: { name: string; email: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [showMascot, setShowMascot] = useShowMascot();

  return (
    <div
      className="relative min-w-0 flex-1"
      onKeyDown={(event) => event.key === "Escape" && setOpen(false)}
      // close when the focus leaves the whole menu
      onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setOpen(false)}
    >
      {open && (
        <div className="absolute bottom-full left-0 z-20 mb-2 w-full rounded-card border border-line-strong bg-raised p-2">
          <label className="flex min-h-10 cursor-pointer items-center gap-2 px-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={showMascot}
              onChange={(event) => setShowMascot(event.target.checked)}
              className="size-4 accent-accent"
            />
            Show mascot
          </label>
        </div>
      )}
      <button
        type="button"
        aria-expanded={open}
        aria-label={`Account menu for ${name}`}
        onClick={(event) => {
          event.currentTarget.focus(); // Safari does not focus buttons on click
          setOpen(!open);
        }}
        className="flex min-h-10 w-full items-center gap-3 rounded-control text-left hover:bg-surface-hover"
      >
        {children}
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-ink">{name}</span>
          <span className="block truncate text-xs text-ink-muted">{email}</span>
        </span>
      </button>
    </div>
  );
}
