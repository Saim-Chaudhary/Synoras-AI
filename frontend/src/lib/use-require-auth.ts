"use client";

// Put this at the top of every page that needs a login:
//
//     const { user, errorMessage, logout, updateUser } = useRequireAuth();
//
// No token, or a token the backend refuses: the visitor is sent to /login. A logout in another
// tab, and the Back button after logging out, are handled here too.

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { fetchMe, getToken, logout as endSession, type User } from "@/lib/auth";
import { leaveToLogin, TOKEN_KEY } from "@/lib/session";

export function useRequireAuth() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false; // stops us from updating a page the visitor has already left

    async function check() {
      if (!getToken()) {
        router.replace("/login");
        return;
      }
      try {
        const me = await fetchMe(); // also proves that the token is still valid
        if (!cancelled) setUser(me);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          // authFetch has already ended the session and is taking the visitor to /login
        } else if (!cancelled) {
          setErrorMessage(error instanceof ApiError ? error.message : "Something went wrong.");
        }
      }
    }

    check();
    return () => {
      cancelled = true;
    };
  }, [router]);

  // Logged out in another tab: the token disappears from the shared storage. And when the page
  // comes back from the browser's back/forward cache (Back after logging out), it may still show
  // the old screen: without a token it must not.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === TOKEN_KEY && event.newValue === null) leaveToLogin();
    }
    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted && !getToken()) leaveToLogin();
    }
    window.addEventListener("storage", onStorage);
    window.addEventListener("pageshow", onPageShow);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("pageshow", onPageShow);
    };
  }, []);

  const logout = useCallback(() => void endSession(), []);

  return { user, errorMessage, logout, updateUser: setUser };
}
