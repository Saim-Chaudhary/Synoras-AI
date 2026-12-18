"use client";

import { useState, type FormEvent } from "react";

import { useShell } from "@/components/app-shell/shell-context";
import { buttonClass } from "@/components/button";
import TextField from "@/components/text-field";
import { MAX_NAME_LENGTH, renameMe } from "@/lib/account";
import { checkName, focusFirstInvalid } from "@/lib/validation";

import { problemText } from "./problem";
import Section from "./section";

function nameProblem(value: string): string | undefined {
  if (value.trim().length > MAX_NAME_LENGTH) return `Use at most ${MAX_NAME_LENGTH} characters.`;
  return checkName(value);
}

export default function NameForm() {
  const { user, updateUser } = useShell();
  const [name, setName] = useState(user.name);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const fieldError = touched ? nameProblem(name) : undefined;
  const unchanged = name.trim() === user.name;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    setSaved(false);
    setError(null);
    const found = nameProblem(name);
    if (found) return focusFirstInvalid(["account-name"], { "account-name": found });
    setBusy(true);
    try {
      updateUser(await renameMe(name.trim()));
      setName(name.trim());
      setSaved(true);
    } catch (problem) {
      setError(problemText(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section id="name-title" title="Profile" description="The name shown in the sidebar and in greetings.">
      <form onSubmit={(event) => void submit(event)} noValidate>
        <TextField
          id="account-name"
          label="Display name"
          autoComplete="name"
          value={name}
          onChange={(value) => {
            setName(value);
            setTouched(false);
            setSaved(false);
          }}
          onBlur={() => setTouched(true)}
          error={fieldError}
          className="mt-0"
        />
        <TextField
          id="account-email"
          label="Email"
          type="email"
          value={user.email}
          onChange={() => undefined}
          hint="Your email cannot be changed."
          readOnly
          className="mt-4"
        />
        {error && (
          <p role="alert" className="mt-3 text-sm text-danger">
            {error}
          </p>
        )}
        {saved && (
          <p role="status" className="mt-3 text-sm text-success">
            Name saved.
          </p>
        )}
        <button type="submit" disabled={busy || unchanged} className={buttonClass("primary", "mt-4")}>
          {busy ? "Saving..." : "Save name"}
        </button>
      </form>
    </Section>
  );
}
