"use client";

// The form to add a memory and the form to edit one (the same fields): text, how long it stays
// true, and a category. Labels are above the fields, a mistake is shown after leaving the field
// or pressing Save, with an icon and words (decisions A26).

import { useState } from "react";

import { buttonClass } from "@/components/button";
import { AlertIcon } from "@/components/icons";
import TextAreaField from "@/components/textarea-field";
import TextField from "@/components/text-field";
import { ApiError } from "@/lib/api";
import { TYPES, type MemoryType } from "@/lib/memories";

export const MAX_TEXT = 500;

export type MemoryValues = { text: string; type: MemoryType; category: string };

type Props = {
  idPrefix: string; // makes the field ids unique when several forms exist on the page
  initial: MemoryValues;
  submitLabel: string;
  busyLabel: string;
  onSubmit: (values: MemoryValues) => Promise<void>; // throws an ApiError when the server says no
  onCancel: () => void;
};

export default function MemoryForm({ idPrefix, initial, submitLabel, busyLabel, onSubmit, onCancel }: Props) {
  const [text, setText] = useState(initial.text);
  const [type, setType] = useState<MemoryType>(initial.type);
  const [category, setCategory] = useState(initial.category);
  const [textError, setTextError] = useState<string | undefined>();
  const [categoryError, setCategoryError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function checkText(value: string): string | undefined {
    if (!value.trim()) return "Write what Synoras should remember.";
    if (value.trim().length > MAX_TEXT) return `Please use at most ${MAX_TEXT} characters.`;
    return undefined;
  }
  function checkCategory(value: string): string | undefined {
    return value.trim().length > 50 ? "Please use at most 50 characters." : undefined;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const wrongText = checkText(text);
    const wrongCategory = checkCategory(category);
    setTextError(wrongText);
    setCategoryError(wrongCategory);
    setFormError(null);
    if (wrongText || wrongCategory) {
      document.getElementById(`${idPrefix}-text`)?.focus(); // the first wrong field
      if (!wrongText) document.getElementById(`${idPrefix}-category`)?.focus();
      return;
    }
    setBusy(true);
    try {
      await onSubmit({ text: text.trim(), type, category: category.trim() });
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
      // The server refuses a secret (422) or a copy (409): both are about the text.
      if (error instanceof ApiError && (error.status === 422 || error.status === 409)) {
        setTextError(message);
        document.getElementById(`${idPrefix}-text`)?.focus();
      } else {
        setFormError(message);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate>
      <TextAreaField
        id={`${idPrefix}-text`}
        label="What should be remembered?"
        value={text}
        onChange={setText}
        onBlur={() => setTextError(checkText(text))}
        rows={3}
        hint={`For example: "I am studying computer science." ${text.length}/${MAX_TEXT}`}
        error={textError}
        className="mt-0"
      />

      <fieldset className="mt-4">
        <legend className="text-sm font-medium text-ink">How long is it likely to stay true?</legend>
        <div className="mt-1.5 grid gap-2 sm:grid-cols-3">
          {TYPES.map((option) => (
            <label
              key={option.value}
              className={`flex min-h-10 cursor-pointer flex-col rounded-control border p-3 text-sm ${
                type === option.value ? "border-accent bg-accent-soft" : "border-line-strong bg-raised hover:bg-surface-hover"
              }`}
            >
              <span className="flex items-center gap-2 font-medium text-ink">
                <input
                  type="radio"
                  name={`${idPrefix}-type`}
                  value={option.value}
                  checked={type === option.value}
                  onChange={() => setType(option.value)}
                  className="size-4 accent-[var(--accent)]"
                />
                {option.label}
              </span>
              <span className="mt-1 text-ink-muted">{option.description}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <TextField
        id={`${idPrefix}-category`}
        label="Category (optional)"
        value={category}
        onChange={setCategory}
        onBlur={() => setCategoryError(checkCategory(category))}
        hint="One word, for example: identity, preference, project, plan."
        error={categoryError}
        className="mt-4"
      />

      {formError && (
        <p role="alert" className="mt-3 flex items-start gap-1.5 text-sm text-danger">
          <AlertIcon className="mt-0.5 size-4 shrink-0" />
          {formError}
        </p>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className={buttonClass("primary")}>
          {busy ? busyLabel : submitLabel}
        </button>
        <button type="button" onClick={onCancel} className={buttonClass("secondary")}>
          Cancel
        </button>
      </div>
    </form>
  );
}
