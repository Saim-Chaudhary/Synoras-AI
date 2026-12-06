"use client";

// The memory numbers and the on/off switch, shared by the Memory page, the chat and the sidebar
// (decisions A58). It sits above the pages (in the (app) layout). The numbers are asked for when
// the app opens, when the page changes, and after anything that changes them (a resolve, a
// confirm, a delete, a new conflict): there is no polling.

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { useShell } from "@/components/app-shell/shell-context";
import { ApiError } from "@/lib/api";
import { memorySummary, setMemorySetting, type MemorySummary } from "@/lib/memories";
import { useLoad } from "@/lib/use-load";

type MemoryState = {
  summary: MemorySummary | null; // null until the first answer
  enabled: boolean;
  refreshSummary: () => Promise<void>;
  setEnabled: (enabled: boolean) => Promise<string | null>; // null = done, or the problem in words
  // What the sidebar badge shows: conflicts to review plus memories that need a check.
  attention: number;
};

const MemoryContext = createContext<MemoryState | null>(null);

export function MemoryProvider({ children }: { children: ReactNode }) {
  const { user } = useShell();
  const pathname = usePathname();
  const [summary, setSummary] = useState<MemorySummary | null>(null);
  const [enabled, setEnabledState] = useState(user.auto_memory);

  const refreshSummary = useCallback(async () => {
    try {
      setSummary(await memorySummary());
    } catch {
      // A missing badge is not worth an error message: the page shows its own errors.
    }
  }, []);

  // Asked again whenever the address changes, so the badge is fresh after leaving a page.
  const loadOnNavigate = useCallback(async () => {
    void pathname;
    await refreshSummary();
  }, [pathname, refreshSummary]);
  useLoad(loadOnNavigate);

  const setEnabled = useCallback(async (value: boolean) => {
    try {
      const result = await setMemorySetting(value);
      setEnabledState(result.memory_enabled);
      return null;
    } catch (error) {
      return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
    }
  }, []);

  const value = useMemo<MemoryState>(
    () => ({
      summary,
      enabled,
      refreshSummary,
      setEnabled,
      attention: summary ? summary.pending_conflicts + summary.needs_check : 0,
    }),
    [summary, enabled, refreshSummary, setEnabled],
  );

  return <MemoryContext value={value}>{children}</MemoryContext>;
}

export function useMemoryState(): MemoryState {
  const value = useContext(MemoryContext);
  if (!value) throw new Error("useMemoryState must be used inside the app layout");
  return value;
}
