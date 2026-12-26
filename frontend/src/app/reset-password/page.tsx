"use client";

// Public page: set a new password with the link an administrator made. The token is in the part of
// the address after "#", which is never sent to a web server.

import Link from "next/link";
import { useState, useSyncExternalStore, type FormEvent } from "react";

import AuthCard from "@/components/auth-card";
import { buttonClass } from "@/components/button";
import TextField from "@/components/text-field";
import { ApiError, apiFetch } from "@/lib/api";

const MIN_LENGTH = 8;

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readToken = () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";

export default function ResetPasswordPage() {
  const token = useSyncExternalStore(subscribe, readToken, () => null); // null while the server draws it
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password.length < MIN_LENGTH) {
      setError(`Use at least ${MIN_LENGTH} characters.`);
      document.getElementById("new-password")?.focus();
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      await apiFetch<void>("/auth/reset-password", { method: "POST", body: { token, new_password: password } });
      setDone(true);
      window.history.replaceState(null, "", window.location.pathname); // the used token leaves the address bar
    } catch (failure) {
      setProblem(failure instanceof ApiError ? failure.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="Set a new password"
      subtitle="Every device is signed out when you do."
      switchPrompt="Know your password?"
      switchLabel="Back to log in"
      switchHref="/login"
      art="memory"
    >
      {done ? (
        <div role="status">
          <p className="text-ink">Your password was changed.</p>
          <Link href="/login" className={buttonClass("primary", "mt-4 w-full")}>
            Log in
          </Link>
        </div>
      ) : token === null ? (
        <p role="status" className="text-ink-muted">Loading...</p>
      ) : token === "" ? (
        <p role="alert" className="text-danger">This address has no reset token. Ask your administrator for a new link.</p>
      ) : (
        <form noValidate onSubmit={submit}>
          {problem && (
            <p role="alert" className="mb-4 rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
              {problem}
            </p>
          )}
          <TextField
            id="new-password"
            label="New password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(value) => {
              setPassword(value);
              setError(undefined);
            }}
            error={error}
            requirements={[{ label: `At least ${MIN_LENGTH} characters`, met: password.length >= MIN_LENGTH }]}
            className=""
          />
          <button type="submit" disabled={busy} className={buttonClass("primary", "mt-5 w-full")}>
            {busy ? "Saving..." : "Set the password"}
          </button>
        </form>
      )}
    </AuthCard>
  );
}
