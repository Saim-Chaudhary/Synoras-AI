// The "Show mascot" setting: on by default, remembered in this browser.

import { usePersistedBoolean } from "@/lib/use-persisted";

export function useShowMascot() {
  return usePersistedBoolean("synoras_show_mascot", true);
}
