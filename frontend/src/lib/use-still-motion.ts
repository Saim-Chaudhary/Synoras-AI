// True when the person asked their computer for less motion. The server cannot know that, so it
// (and the first draw in the browser) says false; React then draws again with the real answer.
// That way the server's page and the browser's first draw are the same.

import { useSyncExternalStore } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function subscribe(changed: () => void): () => void {
  const media = window.matchMedia(QUERY);
  media.addEventListener("change", changed);
  return () => media.removeEventListener("change", changed);
}

export function useStillMotion(): boolean {
  return useSyncExternalStore(subscribe, () => window.matchMedia(QUERY).matches, () => false);
}
