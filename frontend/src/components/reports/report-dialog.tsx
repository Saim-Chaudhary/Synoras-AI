"use client";

// "Export PDF": choose the kind of report, make it, download it. A native <dialog> keeps the focus
// inside and closes with Escape.

import { useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import { CloseIcon, DownloadIcon } from "@/components/icons";
import { ApiError } from "@/lib/api";
import { downloadFile } from "@/lib/download";

type ReportType = "conversation" | "project" | "transparency";
export type ReportTarget = { chat_id: number } | { project_id: number };

const ABOUT: Record<ReportType, { label: string; detail: string }> = {
  conversation: { label: "Conversation summary", detail: "A short summary and the questions you asked." },
  project: { label: "Project summary", detail: "A summary, the tasks, decisions and notes." },
  transparency: {
    label: "AI transparency report",
    detail: "Memories used, conflicts you resolved, which model answered each step, and web searches.",
  },
};

export default function ReportDialog({ target, name, onClose }: { target: ReportTarget; name: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const choices: ReportType[] = ["chat_id" in target ? "conversation" : "project", "transparency"];
  const [type, setType] = useState<ReportType>(choices[0]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const box = dialog.current;
    if (box && !box.open) box.showModal();
  }, []);

  async function make() {
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await downloadFile("/reports", `${type}-report.pdf`, { type, ...target });
      setDone(true);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="report-title"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current?.close()}
      // the dialog is opened from a menu in a list: keep its key presses from reaching that list
      onKeyDown={(event) => event.stopPropagation()}
      className="m-auto max-h-[85vh] w-[min(30rem,calc(100vw-2rem))] whitespace-normal rounded-card border border-line bg-canvas p-0 text-left text-ink shadow-soft backdrop:bg-canvas/75"
    >
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <h2 id="report-title" className="text-lg font-semibold text-ink">
            Export PDF
          </h2>
          <p className="mt-0.5 truncate text-sm text-ink-muted">{name}</p>
        </div>
        <button
          type="button"
          onClick={() => dialog.current?.close()}
          aria-label="Close"
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-control text-ink-muted hover:bg-surface-hover hover:text-ink"
        >
          <CloseIcon className="size-5" />
        </button>
      </div>

      <div className="px-5 py-4">
        <fieldset disabled={busy}>
          <legend className="text-sm font-semibold text-ink">Kind of report</legend>
          {choices.map((choice) => (
            <label key={choice} className="mt-2 flex cursor-pointer gap-3 rounded-control border border-line p-3 has-checked:border-accent has-checked:bg-accent-soft">
              <input type="radio" name="report-type" checked={type === choice} onChange={() => setType(choice)} className="mt-1 size-4 accent-accent" />
              <span>
                <span className="block text-sm font-semibold text-ink">{ABOUT[choice].label}</span>
                <span className="block text-sm text-ink-muted">{ABOUT[choice].detail}</span>
              </span>
            </label>
          ))}
        </fieldset>

        {error && (
          <p role="alert" className="mt-3 rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
            {error}
          </p>
        )}
        <p role="status" className="mt-3 text-sm text-ink-muted">
          {busy ? "Making the report. A written summary can take a moment..." : done ? "The PDF was downloaded." : ""}
        </p>

        <div className="mt-1 flex justify-end gap-2">
          <button type="button" onClick={() => dialog.current?.close()} className={buttonClass("secondary")}>
            Close
          </button>
          <button type="button" disabled={busy} onClick={() => void make()} className={buttonClass("primary")}>
            <DownloadIcon className="size-4" />
            {busy ? "Making..." : error ? "Try again" : "Download"}
          </button>
        </div>
      </div>
    </dialog>
  );
}
