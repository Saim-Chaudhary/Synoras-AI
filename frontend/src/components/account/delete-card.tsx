"use client";

// Delete my account: the word DELETE and the password are both needed (decisions A81).
// Same pattern as "Delete all memories" on the Memory page.

import { useState, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import TextField from "@/components/text-field";
import { deleteAccount } from "@/lib/account";
import { ApiError } from "@/lib/api";
import { leaveToLogin } from "@/lib/session";

import { problemText } from "./problem";
import Section from "./section";

const WORD = "DELETE";

export default function DeleteCard() {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ field: boolean; text: string } | null>(null);

  function close() {
    setOpen(false);
    setTyped("");
    setPassword("");
    setError(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (typed !== WORD || !password) return;
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(password);
      leaveToLogin("Your account and all its data were deleted.");
    } catch (problem) {
      const wrong = problem instanceof ApiError && problem.status === 400;
      setError({ field: wrong, text: wrong ? "That is not your password." : problemText(problem) });
      setBusy(false);
      if (wrong) document.getElementById("delete-password")?.focus();
    }
  }

  return (
    <Section
      id="delete-title"
      title="Danger zone"
      danger
      description="Delete my account removes your chats, documents and their files, the knowledge graph, memories, projects, tasks and notes. This cannot be undone."
    >
      {!open ? (
        <button type="button" onClick={() => setOpen(true)} className={buttonClass("secondary", "!border-danger-line !text-danger")}>
          Delete my account
        </button>
      ) : (
        <form onSubmit={(event) => void submit(event)} noValidate className="rounded-card border border-danger-line bg-danger-soft p-4" onKeyDown={(event) => event.key === "Escape" && close()}>
          <TextField
            id="delete-confirm"
            label={`Type ${WORD} to confirm`}
            value={typed}
            onChange={setTyped}
            autoComplete="off"
            className="mt-0"
          />
          <TextField
            id="delete-password"
            label="Your password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(value) => {
              setPassword(value);
              setError(null);
            }}
            error={error?.field ? error.text : undefined}
            className="mt-4"
          />
          {error && !error.field && (
            <p role="alert" className="mt-3 text-sm text-danger">
              {error.text}
            </p>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="submit" disabled={typed !== WORD || !password || busy} className={buttonClass("danger")}>
              {busy ? "Deleting..." : "Delete my account"}
            </button>
            <button type="button" onClick={close} className={buttonClass("secondary")}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </Section>
  );
}
