"use client";

import { useState, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import TextField from "@/components/text-field";
import { ApiError } from "@/lib/api";
import { changePassword } from "@/lib/account";
import { checkNewPassword, checkPasswordPresent, focusFirstInvalid, MIN_PASSWORD_LENGTH } from "@/lib/validation";

import { problemText } from "./problem";
import Section from "./section";

type Field = "current" | "next" | "again";
const IDS: Record<Field, string> = { current: "current-password", next: "new-password", again: "confirm-password" };

export default function PasswordForm() {
  const [values, setValues] = useState<Record<Field, string>>({ current: "", next: "", again: "" });
  const [touched, setTouched] = useState<Record<Field, boolean>>({ current: false, next: false, again: false });
  const [serverError, setServerError] = useState<{ field: Field | null; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const found: Record<Field, string | undefined> = {
    current: checkPasswordPresent(values.current),
    next:
      checkNewPassword(values.next) ??
      (values.next && values.next === values.current ? "Choose a password that is different from the current one." : undefined),
    again: values.again !== values.next ? "The two new passwords do not match." : undefined,
  };
  const shown = (field: Field) => (touched[field] ? found[field] : undefined);

  function edit(field: Field) {
    return (value: string) => {
      setValues((current) => ({ ...current, [field]: value }));
      setTouched((current) => ({ ...current, [field]: false }));
      setServerError(null);
      setDone(false);
    };
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    setServerError(null);
    setTouched({ current: true, next: true, again: true });
    if (found.current || found.next || found.again) {
      focusFirstInvalid(
        [IDS.current, IDS.next, IDS.again],
        { [IDS.current]: found.current, [IDS.next]: found.next, [IDS.again]: found.again },
      );
      return;
    }
    setBusy(true);
    try {
      await changePassword(values.current, values.next);
      setValues({ current: "", next: "", again: "" });
      setTouched({ current: false, next: false, again: false });
      setDone(true);
    } catch (problem) {
      const wrongCurrent = problem instanceof ApiError && problem.status === 400;
      setServerError({ field: wrongCurrent ? "current" : null, text: wrongCurrent ? "That is not your current password." : problemText(problem) });
      if (wrongCurrent) document.getElementById(IDS.current)?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section id="password-title" title="Password" description="Changing it signs your other devices out. This one stays signed in.">
      <form onSubmit={(event) => void submit(event)} noValidate>
        <TextField
          id={IDS.current}
          label="Current password"
          type="password"
          autoComplete="current-password"
          value={values.current}
          onChange={edit("current")}
          onBlur={() => setTouched((t) => ({ ...t, current: true }))}
          error={shown("current") ?? (serverError?.field === "current" ? serverError.text : undefined)}
          className="mt-0"
        />
        <TextField
          id={IDS.next}
          label="New password"
          type="password"
          autoComplete="new-password"
          value={values.next}
          onChange={edit("next")}
          onBlur={() => setTouched((t) => ({ ...t, next: true }))}
          error={shown("next")}
          requirements={[
            { label: `At least ${MIN_PASSWORD_LENGTH} characters`, met: values.next.length >= MIN_PASSWORD_LENGTH },
            { label: "Different from the current password", met: values.next.length > 0 && values.next !== values.current },
          ]}
          className="mt-4"
        />
        <TextField
          id={IDS.again}
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          value={values.again}
          onChange={edit("again")}
          onBlur={() => setTouched((t) => ({ ...t, again: true }))}
          error={shown("again")}
          className="mt-4"
        />
        {serverError && serverError.field === null && (
          <p role="alert" className="mt-3 text-sm text-danger">
            {serverError.text}
          </p>
        )}
        {done && (
          <p role="status" className="mt-3 text-sm text-success">
            Password changed. Your other devices were signed out.
          </p>
        )}
        <button type="submit" disabled={busy} className={buttonClass("primary", "mt-4")}>
          {busy ? "Changing..." : "Change password"}
        </button>
      </form>
    </Section>
  );
}
