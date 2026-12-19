"use client";

// The account button at the bottom of the sidebar. It opens a small card with who you are,
// Profile, and "Log out". In the collapsed sidebar only the round badge is shown and the card
// opens to the right of the strip.

import Link from "next/link";
import { useCallback, useRef, useState, type ReactNode } from "react";

import Avatar from "@/components/avatar";
import { LogOutIcon, UserIcon } from "@/components/icons";
import { useDismiss } from "@/lib/use-dismiss";

type Props = {
  name: string;
  email: string;
  onLogout: () => void;
  onNavigate?: () => void; // closes the phone drawer when a link was followed
  compact?: boolean;
  children: ReactNode; // the round badge
};

const ITEM =
  "flex min-h-10 w-full items-center gap-3 rounded-control px-3 text-left text-sm font-medium text-ink hover:bg-surface-hover focus-visible:bg-surface-hover disabled:opacity-50";

export default function UserMenu({ name, email, onLogout, onNavigate, compact = false, children }: Props) {
  const [open, setOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, box, trigger); // Escape gives focus back to the account button

  return (
    <div
      ref={box}
      className="relative w-full min-w-0"
      // close when the focus leaves the whole menu
      onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setOpen(false)}
    >
      {open && (
        <div
          role="menu"
          aria-label="Account"
          className={`menu-pop absolute z-40 overflow-hidden rounded-card border border-line bg-raised shadow-soft ${
            compact ? "bottom-0 left-full ml-3 w-64 origin-bottom-left" : "inset-x-0 bottom-full mb-2 origin-bottom"
          }`}
        >
          <div className="flex items-center gap-3 px-4 py-3">
            <Avatar name={name} />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-ink">{name}</p>
              <p className="truncate text-xs text-ink-muted">{email}</p>
            </div>
          </div>
          <div className="border-t border-line p-1.5">
            <Link
              href="/account"
              role="menuitem"
              autoFocus
              onClick={() => {
                setOpen(false);
                onNavigate?.();
              }}
              className={ITEM}
            >
              <UserIcon className="size-4 text-ink-muted" />
              Profile
            </Link>
            <button
              type="button"
              role="menuitem"
              disabled={loggingOut}
              onClick={() => {
                setLoggingOut(true);
                onLogout();
              }}
              className={ITEM}
            >
              <LogOutIcon className="size-4 text-ink-muted" />
              {loggingOut ? "Logging out..." : "Log out"}
            </button>
          </div>
        </div>
      )}
      <button
        ref={trigger}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`${name} ${email}, account menu`}
        title={`${name} (${email})`}
        onClick={(event) => {
          event.currentTarget.focus(); // Safari does not focus buttons on click
          setOpen(!open);
        }}
        className={`flex min-h-10 items-center gap-3 rounded-control text-left hover:bg-surface-hover ${
          compact ? "mx-auto size-10 justify-center" : "w-full px-1"
        } ${open ? "bg-surface-hover" : ""}`}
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
