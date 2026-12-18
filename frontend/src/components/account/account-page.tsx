"use client";

import { useShell } from "@/components/app-shell/shell-context";
import Avatar from "@/components/avatar";
import { formatDate } from "@/lib/format";

import DataCard from "./data-card";
import DeleteCard from "./delete-card";
import NameForm from "./name-form";
import PasswordForm from "./password-form";
import PreferencesCard from "./preferences-card";
import SessionsCard from "./sessions-card";

// The page /account (decisions A79 to A82): who you are on top, then one block per topic.
export default function AccountPage() {
  const { user } = useShell();

  return (
    <div className="mx-auto w-full max-w-4xl px-4 pb-16 pt-8 sm:px-8">
      <header className="flex flex-wrap items-center gap-5 pb-8">
        <Avatar name={user.name} size="xl" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-3xl font-bold text-ink">{user.name}</h1>
          <p className="mt-0.5 truncate text-ink-muted">{user.email}</p>
          <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-muted">
            <span className="rounded-full bg-accent-soft px-3 py-0.5 font-medium text-accent">
              {user.role === "Administrator" ? "Administrator" : "User"}
            </span>
            <span>Member since {formatDate(user.created_at)}</span>
          </p>
        </div>
      </header>

      <NameForm />
      <PasswordForm />
      <DataCard />
      <PreferencesCard />
      <SessionsCard />
      <DeleteCard />
    </div>
  );
}
