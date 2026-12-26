// Ending a session in the browser (decisions A79). Everything that leaves the logged-in area goes
// through here, so a logout, a refused token and a deleted account all clean up the same way.
//
// Only browser code may call these (they use window).

export const TOKEN_KEY = "synoras_token";

// Things that belong to the DEVICE, not to the person, so they stay after logout (decisions A79):
// the theme, whether the mascot is shown, the sidebar and project-list folding.
const KEEP_KEYS = new Set(["synoras_theme", "synoras_show_mascot", "synoras_mascot_animations", "synoras_sidebar_collapsed", "synoras_projects_open"]);

const MESSAGE_KEY = "synoras_signed_out_message";
const PUBLIC_PATHS = ["/login", "/register", "/forgot-password", "/reset-password"];

// Sent before the page leaves, so a streaming reply can be stopped (the chat listens to it).
export const SIGNING_OUT_EVENT = "synoras:signing-out";

// Everything the app saved for this user in this browser: the token, the chat scopes, the
// "Is this still true?" later list, a draft, the graph focus. Theme and similar are kept.
export function clearUserData(): void {
  for (const storage of [safe(() => window.localStorage), safe(() => window.sessionStorage)]) {
    if (!storage) continue;
    try {
      const keys: string[] = [];
      for (let i = 0; i < storage.length; i++) keys.push(storage.key(i) ?? "");
      for (const key of keys) {
        if (key.startsWith("synoras_") && !KEEP_KEYS.has(key)) storage.removeItem(key);
      }
    } catch {
      // storage blocked: nothing was saved there anyway
    }
  }
}

function safe<T>(read: () => T): T | null {
  try {
    return read();
  } catch {
    return null;
  }
}

let leaving = false;

// Clean up and go to the login page. A short message can wait for the login page to show it.
// A full page load (not a client-side route change) throws away every cached chat, memory and
// project that React still holds in memory.
export function leaveToLogin(message?: string): void {
  clearUserData();
  if (message) safe(() => window.sessionStorage.setItem(MESSAGE_KEY, message));
  if (PUBLIC_PATHS.includes(window.location.pathname) || leaving) return; // no redirect loop
  leaving = true;
  window.dispatchEvent(new Event(SIGNING_OUT_EVENT));
  window.location.replace("/login");
}

// The login page shows this once ("You were signed out.").
export function takeSessionMessage(): string | null {
  const message = safe(() => window.sessionStorage.getItem(MESSAGE_KEY));
  safe(() => window.sessionStorage.removeItem(MESSAGE_KEY));
  return message;
}
