// The "Show mascot" setting: on by default, remembered in this browser.

import { usePersistedBoolean } from "@/lib/use-persisted";

export function useShowMascot() {
  return usePersistedBoolean("synoras_show_mascot", true);
}

// Off: a calm, still mascot that only shows when it is thinking (decisions A106).
export function useMascotAnimations() {
  return usePersistedBoolean("synoras_mascot_animations", true);
}
