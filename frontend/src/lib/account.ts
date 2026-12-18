// The Account page's calls to the backend (decisions A79 to A82).

import { authFetch, setToken, type User } from "@/lib/auth";

export type AccountOverview = {
  chats: number;
  documents: number;
  memories: number;
  projects: number;
  memory_enabled: boolean;
};

export const MAX_NAME_LENGTH = 100; // the same limit as the database column

export const getOverview = () => authFetch<AccountOverview>("/account/overview");

export const renameMe = (name: string) => authFetch<User>("/auth/me", { method: "PATCH", body: { name } });

// This device gets a new token and stays signed in; every other device is signed out.
export async function changePassword(current: string, next: string): Promise<void> {
  const result = await authFetch<{ access_token: string }>("/auth/change-password", {
    method: "POST",
    body: { current_password: current, new_password: next },
  });
  setToken(result.access_token);
}

export const logoutEverywhere = () => authFetch<void>("/auth/logout-all", { method: "POST" });

export const deleteAccount = (password: string) =>
  authFetch<void>("/account", { method: "DELETE", body: { password, confirm: "DELETE" } });
