"use client";

// The on/off switch for memory. Used on the Memory page and on the Account page, so both
// show and change the same setting.

import { useState } from "react";

import Switch from "@/components/switch";

import { useMemoryState } from "./memory-provider";

export default function MemorySwitch({ onError }: { onError?: (message: string | null) => void }) {
  const { enabled, setEnabled } = useMemoryState();
  const [busy, setBusy] = useState(false);

  async function toggle() {
    setBusy(true);
    onError?.(null);
    const problem = await setEnabled(!enabled);
    if (problem) onError?.(problem);
    setBusy(false);
  }

  return (
    <div className="flex items-center gap-3">
      <span id="memory-switch-label" className="text-sm font-medium text-ink">
        {enabled ? "Memory is on" : "Memory is off"}
      </span>
      <Switch checked={enabled} onChange={() => void toggle()} labelledBy="memory-switch-label" disabled={busy} />
    </div>
  );
}
