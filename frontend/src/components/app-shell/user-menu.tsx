"use client";

// The account button at the bottom of the sidebar. It opens a small menu with settings and
// "Log out". In the collapsed sidebar only the round letter is shown.

import { useState, type ReactNode } from "react";

import { LogOutIcon } from "@/components/icons";
import { useShowMascot } from "@/components/mascot/use-show-mascot";

type Props = {
  name: string;
  email: string;
  onLogout: () => void;
  compact?: boolean;
  children: ReactNode; // the round letter
};

export default function UserMenu({ name, email, onLogout, compact = false, children }: Props) {
  const [open, setOpen] = useState(false);
  const [showMascot, setShowMascot] = useShowMascot();

  return (
    <div
      className="relative w-full min-w-0"
      onKeyDown={(event) => event.key === "Escape" && setOpen(false)}
      // close when the focus leaves the whole menu
      onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setOpen(false)}
    >
      {open && (
        <div
          className={`absolute bottom-full left-0 z-40 mb-2 rounded-card border border-line-strong bg-raised p-2 shadow-lg ${
            compact ? "w-56" : "w-full"
          }`}
        >
          <p className="break-words px-2 py-1 text-xs text-ink-muted">{email}</p>
          <label className="flex min-h-10 cursor-pointer items-center gap-2 rounded-control px-2 text-sm text-ink hover:bg-surface-hover">
            <input
              type="checkbox"
              checked={showMascot}
              onChange={(event) => setShowMascot(event.target.checked)}
              className="size-4 accent-accent"
            />
            Show mascot
          </label>
          <button
            type="button"
            onClick={onLogout}
            className="flex min-h-10 w-full items-center gap-2 rounded-control px-2 text-left text-sm text-ink hover:bg-surface-hover"
          >
            <LogOutIcon className="size-4" />
            Log out
          </button>
        </div>
      )}
      <button
        type="button"
        aria-expanded={open}
        aria-label={`Account menu for ${name}`}
        title={`${name} (${email})`}
        onClick={(event) => {
          event.currentTarget.focus(); // Safari does not focus buttons on click
          setOpen(!open);
        }}
        className={`flex min-h-10 items-center gap-3 rounded-control text-left hover:bg-surface-hover ${
          compact ? "mx-auto size-10 justify-center" : "w-full px-1"
        }`}
      >
        {children}
        {!compact && (
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-ink">{name}</span>
            <span className="block truncate text-xs text-ink-muted">{email}</span>
          </span>
        )}
      </button>
    </div>
  );
}
