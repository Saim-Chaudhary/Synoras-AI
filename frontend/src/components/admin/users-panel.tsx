"use client";

// The user list: account fields and counts only, with deactivate, reactivate and reset link.

import { useCallback, useEffect, useState } from "react";

import { useShell } from "@/components/app-shell/shell-context";
import { buttonClass } from "@/components/button";
import CopyButton from "@/components/chat/copy-button";
import ConfirmBox from "@/components/confirm-box";
import {
  listAdminActions,
  listUsers,
  makeResetLink,
  setUserActive,
  USERS_PER_PAGE,
  type AdminAction,
  type AdminUser,
  type ResetLink,
  type UserPage,
} from "@/lib/admin";
import { formatDate, formatDateTime } from "@/lib/format";
import { useLoad } from "@/lib/use-load";

const ACTIONS: Record<string, string> = {
  deactivate: "deactivated",
  reactivate: "reactivated",
  reset_link: "made a reset link for",
  promote: "made an administrator of",
  demote: "removed administrator rights from",
};

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

function UserCard({ user, mine, onChanged }: { user: AdminUser; mine: boolean; onChanged: () => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [link, setLink] = useState<ResetLink | null>(null);
  const active = user.status === "Active";

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
    } catch (error) {
      setProblem(messageOf(error));
    } finally {
      setBusy(false);
    }
  }

  const toggle = () =>
    run(async () => {
      await setUserActive(user.user_id, !active);
      setAsking(false);
      setLink(null);
      onChanged();
    });

  return (
    <li className="border-b border-line py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="break-words font-semibold text-ink">
            {user.name}
            {mine && <span className="font-normal text-ink-muted"> (you)</span>}
          </p>
          <p className="break-all text-sm text-ink-muted">{user.email}</p>
          <p className="mt-1 flex flex-wrap gap-1.5 text-xs">
            <span className="rounded-full border border-line px-2 py-0.5 text-ink-muted">{user.role}</span>
            <span className={`rounded-full border px-2 py-0.5 ${active ? "border-success-line bg-success-soft text-success" : "border-danger-line bg-danger-soft text-danger"}`}>
              {user.status}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {active && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(async () => {
                setLink(await makeResetLink(user.user_id));
                onChanged();
              })}
              className={buttonClass("secondary")}
            >
              Reset link
            </button>
          )}
          {!mine && (
            <button type="button" disabled={busy} onClick={() => (active ? setAsking(true) : void toggle())} className={buttonClass("secondary")}>
              {active ? "Deactivate" : "Reactivate"}
            </button>
          )}
        </div>
      </div>

      <dl className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-muted">
        {[
          ["Created", formatDate(user.created_at)],
          ["Last login", user.last_login_at ? formatDateTime(user.last_login_at) : "not yet"],
          ["Chats", user.chats],
          ["Documents", user.documents],
          ["Memories", user.memories],
          ["Projects", user.projects],
        ].map(([name, value]) => (
          <div key={name} className="flex gap-1.5">
            <dt>{name}:</dt>
            <dd className="tabular-nums text-ink">{value}</dd>
          </div>
        ))}
      </dl>

      {asking && (
        <div className="mt-3 max-w-xl">
          <ConfirmBox
            safe
            title={`Deactivate ${user.email}?`}
            detail="They are signed out at once and cannot log in. Their data is kept, and you can reactivate the account."
            confirmLabel="Deactivate"
            busyLabel="Deactivating..."
            busy={busy}
            onConfirm={() => void toggle()}
            onCancel={() => setAsking(false)}
          />
        </div>
      )}
      {link && (
        <div role="status" className="mt-3 max-w-xl rounded-card border border-line bg-surface p-3 text-sm">
          <p className="font-semibold text-ink">Reset link (shown only now)</p>
          <p className="mt-1 text-ink-muted">
            Works once, until {formatDateTime(link.expires_at)}. {link.emailed ? "It was also emailed to the user." : "Copy it and give it to the user."}
          </p>
          {link.email_problem && <p className="mt-1 text-danger">{link.email_problem}</p>}
          <div className="mt-2 flex items-center gap-2">
            <input
              readOnly
              aria-label="Reset link"
              value={link.link}
              onFocus={(e) => e.target.select()}
              className="h-10 min-w-0 flex-1 rounded-control border border-line-strong bg-raised px-2 font-mono text-base text-ink"
            />
            <CopyButton text={link.link} label="Copy the link" />
          </div>
          <button type="button" onClick={() => setLink(null)} className={buttonClass("quiet", "mt-2")}>
            Close
          </button>
        </div>
      )}
      {problem && <p role="alert" className="mt-2 text-sm text-danger">{problem}</p>}
    </li>
  );
}

export default function UsersPanel() {
  const { user: me } = useShell();
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<UserPage | null>(null);
  const [actions, setActions] = useState<AdminAction[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [version, setVersion] = useState(0); // goes up after every change, to load again

  useEffect(() => {
    let stale = false;
    const timer = setTimeout(async () => {
      try {
        const found = await listUsers(search, offset);
        if (!stale) {
          setPage(found);
          setProblem(null);
        }
      } catch (error) {
        if (!stale) setProblem(messageOf(error));
      }
    }, search ? 250 : 0);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [search, offset, version]);

  useLoad(
    useCallback(async () => {
      void version;
      try {
        setActions(await listAdminActions());
      } catch {
        setActions([]);
      }
    }, [version]),
  );

  return (
    <>
      <label className="block max-w-sm text-sm text-ink-muted">
        Search by name or email
        <input
          type="search"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setOffset(0);
          }}
          className="mt-1 block h-10 w-full rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
        />
      </label>

      {problem && (
        <div role="alert" className="mt-4 rounded-card border border-danger-line bg-danger-soft p-3 text-danger">
          <p>{problem}</p>
          <button type="button" onClick={() => setVersion(version + 1)} className={buttonClass("secondary", "mt-2")}>
            Try again
          </button>
        </div>
      )}
      {!page ? (
        !problem && <p role="status" className="py-8 text-ink-muted">Loading users...</p>
      ) : (
        <>
          <ul aria-label="Users" className="mt-4 border-t border-line">
            {page.items.map((user) => (
              <UserCard key={user.user_id} user={user} mine={user.user_id === me.user_id} onChanged={() => setVersion((v) => v + 1)} />
            ))}
          </ul>
          {page.total === 0 && <p className="py-6 text-ink-muted">No account matches.</p>}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-ink-muted">
              {page.total === 0 ? "0 accounts" : `${offset + 1} to ${offset + page.items.length} of ${page.total}`}
            </p>
            <div className="flex gap-2">
              <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(offset - USERS_PER_PAGE, 0))} className={buttonClass("secondary")}>
                Previous
              </button>
              <button type="button" disabled={offset + USERS_PER_PAGE >= page.total} onClick={() => setOffset(offset + USERS_PER_PAGE)} className={buttonClass("secondary")}>
                Next
              </button>
            </div>
          </div>
        </>
      )}

      <h2 className="mt-10 text-lg font-semibold text-ink">Admin log</h2>
      {actions.length === 0 ? (
        <p className="mt-2 text-sm text-ink-muted">No administrator action yet.</p>
      ) : (
        <ul className="mt-2 border-t border-line text-sm">
          {actions.map((action) => (
            <li key={action.action_id} className="flex flex-wrap justify-between gap-x-4 border-b border-line py-2">
              <span className="min-w-0 break-all text-ink">
                {action.admin} {ACTIONS[action.action] ?? action.action} {action.target}
              </span>
              <span className="text-ink-muted">{formatDateTime(action.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
