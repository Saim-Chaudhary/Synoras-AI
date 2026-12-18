"use client";

// A quiet line above the message box in a chat of a project: "2 suggested updates · Review", a
// "paused" note, and the "Check this chat for updates" button (decisions A77).
//
// It looks at the server only a few times (no permanent loop): when the chat opens, after a reply, a
// few minutes after a reply (the reading happens after the chat has been quiet for a while), when the
// browser tab is shown again, and a few times after the button was pressed.

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { useChat } from "@/components/chat/chat-provider";
import { ApiError } from "@/lib/api";
import { checkChat, getTracking, type Tracking } from "@/lib/tracking";
import { useLoad } from "@/lib/use-load";

const AFTER_REPLY_MS = [2 * 60_000, 6 * 60_000, 12 * 60_000]; // three looks after a reply
const AFTER_CHECK_MS = 6000;
const CHECK_LOOKS = 6;

export default function TrackingNotice() {
  const { project, activeChatId, phase } = useChat();
  const projectId = project?.project_id ?? null;
  const [tracking, setTracking] = useState<Tracking | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const stopCheck = useRef<(() => void) | null>(null);
  const settled = phase === "idle";

  const look = useCallback(async () => {
    if (projectId === null) return null;
    try {
      const found = await getTracking(projectId);
      setTracking(found);
      return found;
    } catch {
      return null; // a failed look is not shown: the next one tries again
    }
  }, [projectId]);

  // When the chat opens, and each time a reply is finished.
  useLoad(
    useCallback(() => {
      void (settled ? look() : null);
    }, [look, settled]),
  );

  // A few more looks after a reply, and when the tab is shown again.
  useEffect(() => {
    if (projectId === null || activeChatId === null || !settled) return;
    const timers = AFTER_REPLY_MS.map((wait) => setTimeout(() => void look(), wait));
    const onShow = () => {
      if (document.visibilityState === "visible") void look();
    };
    document.addEventListener("visibilitychange", onShow);
    return () => {
      timers.forEach(clearTimeout);
      document.removeEventListener("visibilitychange", onShow);
    };
  }, [projectId, activeChatId, settled, look]);

  useEffect(() => () => stopCheck.current?.(), []);

  async function check() {
    if (projectId === null || activeChatId === null) return;
    setChecking(true);
    setNote(null);
    try {
      await checkChat(projectId, activeChatId);
    } catch (problem) {
      setChecking(false);
      setNote(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
      return;
    }
    setNote("Checking this chat. New suggestions will appear here.");
    let looks = 0;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const before = tracking?.pending_count ?? 0;
    const next = () => {
      timer = setTimeout(async () => {
        if (stopped) return;
        const found = await look();
        looks += 1;
        if (found && found.pending_count > before) {
          setNote(null);
          setChecking(false);
        } else if (looks >= CHECK_LOOKS) {
          setNote("Done. Nothing new to suggest from this chat (yet).");
          setChecking(false);
        } else next();
      }, AFTER_CHECK_MS);
    };
    next();
    stopCheck.current = () => {
      stopped = true;
      clearTimeout(timer);
    };
  }

  if (projectId === null || activeChatId === null || !tracking || !tracking.enabled || !tracking.provider_set) return null;
  const pending = tracking.pending_count;

  return (
    <div aria-live="polite" className="tracking-notice">
      {pending > 0 && (
        <Link href={`/projects/${projectId}/progress`} className="tracking-link font-medium text-ink">
          {pending} suggested {pending === 1 ? "update" : "updates"} · Review
        </Link>
      )}
      {tracking.paused && <span className="text-ink-muted">{tracking.paused_message ?? "Project tracking is paused. Try again later."}</span>}
      {note && <span className="text-ink-muted">{note}</span>}
      <button type="button" disabled={checking} onClick={() => void check()} className="tracking-link ml-auto">
        {checking ? "Checking..." : "Check this chat for updates"}
      </button>
    </div>
  );
}
