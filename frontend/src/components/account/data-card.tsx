"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { buttonClass } from "@/components/button";
import MemorySwitch from "@/components/memory/memory-switch";
import { getOverview, type AccountOverview } from "@/lib/account";
import { useLoad } from "@/lib/use-load";

import { problemText } from "./problem";
import Section from "./section";

const ROWS: { key: keyof Omit<AccountOverview, "memory_enabled">; label: string; href: string }[] = [
  { key: "chats", label: "Chats", href: "/chat" },
  { key: "documents", label: "Documents", href: "/knowledge" },
  { key: "memories", label: "Memories", href: "/memory" },
  { key: "projects", label: "Projects", href: "/projects" },
];

// The counts come from one cheap request. Each row is a link to the page that shows the items.
export default function DataCard() {
  const [overview, setOverview] = useState<AccountOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [switchError, setSwitchError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setOverview(await getOverview());
      setError(null);
    } catch (problem) {
      setError(problemText(problem));
    }
  }, []);
  useLoad(load);

  return (
    <Section id="data-title" title="Your data" description="What is stored for you. Open a tile to see it.">
      {error && (
        <div role="alert">
          <p className="text-sm text-danger">{error}</p>
          <button type="button" onClick={() => void load()} className={buttonClass("secondary", "mt-2")}>
            Try again
          </button>
        </div>
      )}
      {!error && !overview && (
        <p role="status" className="text-sm text-ink-muted">
          Counting...
        </p>
      )}
      {overview && (
        <ul className="grid grid-cols-2 gap-3">
          {ROWS.map((row) => (
            <li key={row.key}>
              <Link
                href={row.href}
                className="block rounded-card border border-line bg-raised px-4 py-3 hover:border-accent hover:bg-surface-hover"
              >
                <span className="block font-display text-3xl font-bold leading-tight text-ink">{overview[row.key]}</span>
                <span className="text-sm text-ink-muted">{row.label}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-card border border-line px-4 py-2">
        <MemorySwitch onError={setSwitchError} />
        <Link href="/memory" className="inline-flex min-h-10 items-center text-sm font-medium text-accent underline underline-offset-4 hover:text-accent-hover">
          Open Memory
        </Link>
      </div>
      {switchError && (
        <p role="alert" className="mt-2 text-sm text-danger">
          {switchError}
        </p>
      )}
    </Section>
  );
}
