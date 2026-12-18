// Keeps the login token in the browser and attaches it to requests.
//
// The token is stored in localStorage: simple, and it survives a page refresh. The cost is that
// any script running on the page could read it, which is acceptable for this sample UI
// (see decisions A18). Next.js renders pages on the server first, where localStorage does not
// exist, so these functions must only be called from the browser (inside effects or handlers).

import { ApiError, apiFetch, type HttpMethod } from "@/lib/api";
import { leaveToLogin, TOKEN_KEY, SIGNING_OUT_EVENT } from "@/lib/session";

export type User = {
  user_id: number;
  name: string;
  email: string;
  role: string;
  status: string;
  auto_memory: boolean;
  created_at: string; // "Member since"
};

type TokenResponse = { access_token: string; token_type: string };
type RegisterResponse = TokenResponse & { user: User };

export function getToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // storage can be blocked (private mode): act as "not logged in"
  }
}

export function setToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // ignore: the user will simply have to log in again after a refresh
  }
}

// Creating an account also logs you in (SRS UC-1): the backend sends a token with the new user.
export async function register(name: string, email: string, password: string): Promise<User> {
  const result = await apiFetch<RegisterResponse>("/auth/register", {
    method: "POST",
    body: { name, email, password },
  });
  setToken(result.access_token);
  return result.user;
}

export async function login(email: string, password: string): Promise<void> {
  const result = await apiFetch<TokenResponse>("/auth/login", {
    method: "POST",
    body: { email, password },
  });
  setToken(result.access_token);
}

// Log out: the server ends THIS session first (so the token is useless even if somebody copied
// it), then the browser forgets everything and goes to the login page. If the server cannot be
// reached the browser still logs out; the token then simply runs out by itself.
export async function logout(): Promise<void> {
  window.dispatchEvent(new Event(SIGNING_OUT_EVENT)); // stops a streaming reply
  const token = getToken();
  if (token) {
    const wait = new Promise<void>((resolve) => setTimeout(resolve, 4000));
    await Promise.race([apiFetch<void>("/auth/logout", { method: "POST", token }).catch(() => undefined), wait]);
  }
  leaveToLogin();
}

// The token is refused (401): ended elsewhere, expired or the account is gone. Clean up and go to
// the login page with a short message. Does nothing twice and nothing on the login page itself.
export function sessionEnded(): void {
  leaveToLogin("You were signed out. Please log in again.");
}

// Like apiFetch, but adds the stored token. Use this for every page that needs a login.
// If the backend says the token is no good (401), the session is ended for good.
export async function authFetch<T>(
  path: string,
  options: { method?: HttpMethod; body?: unknown } = {},
): Promise<T> {
  const token = getToken();
  if (!token) throw new ApiError(401, "Not logged in.");
  try {
    return await apiFetch<T>(path, { ...options, token });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) sessionEnded();
    throw error;
  }
}

export function fetchMe(): Promise<User> {
  return authFetch<User>("/auth/me");
}
