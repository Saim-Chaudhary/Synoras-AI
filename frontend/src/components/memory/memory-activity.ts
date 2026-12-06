// After a reply, the Celery worker may save a memory or notice a conflict. The stream cannot
// say so (the job runs after "done"), so the chat asks a few times and then gives up
// (decisions A59). At most THREE calls, 3 s, 9 s and 19 s after the reply, and it stops at the
// first answer that has something in it. The caller only starts it when memory is on.

import { memoryActivity, type MemoryActivity } from "@/lib/memories";

const WAITS_MS = [3000, 6000, 10000]; // between the reply and call 1, call 1 and 2, call 2 and 3

// Returns a function that stops the watching (a new message, another chat, leaving the page).
export function watchMemoryActivity(
  chatId: number,
  messageId: number,
  onFound: (activity: MemoryActivity) => void,
  stillWanted: () => boolean = () => true,
): () => void {
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const next = (attempt: number) => {
    if (stopped || attempt >= WAITS_MS.length) return;
    timer = setTimeout(async () => {
      if (stopped || !stillWanted()) return;
      try {
        const found = await memoryActivity(chatId, messageId);
        if (stopped) return;
        if (found.saved.length > 0 || found.conflicts.length > 0) return onFound(found);
      } catch {
        // a failed look counts as one of the three
      }
      next(attempt + 1);
    }, WAITS_MS[attempt]);
  };
  next(0);

  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
