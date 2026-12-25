"use client";

// Under a plan answer: "Create project with N tasks". The button only opens a window where the
// name and the tasks can be changed; nothing is created until "Create project" is pressed there.

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import { CloseIcon, FolderIcon } from "@/components/icons";
import { useProjects } from "@/components/projects/projects-provider";
import { ApiError } from "@/lib/api";
import { emitMascotEvent } from "@/lib/mascot-life";
import { createProjectFromPlan, type PlanInfo } from "@/lib/web";

type Props = {
  chatId: number;
  messageId: number;
  plan: PlanInfo;
  onCreated: (plan: PlanInfo, movedAs: string | null) => void; // the project name if the chat moved
};

function Dialog({ chatId, messageId, plan, onCreated, onClose }: Props & { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { refresh } = useProjects();
  const [name, setName] = useState(plan.project_name);
  const [tasks, setTasks] = useState(plan.tasks.map((task) => ({ ...task, chosen: true })));
  const [error, setError] = useState<string | null>(null);
  const [moveChat, setMoveChat] = useState(true);
  const [saving, setSaving] = useState(false);
  const chosen = tasks.filter((task) => task.chosen && task.title.trim());

  useEffect(() => {
    const box = dialog.current;
    if (box && !box.open) box.showModal();
  }, []);

  function change(index: number, part: { title?: string; chosen?: boolean }) {
    setTasks((all) => all.map((task, i) => (i === index ? { ...task, ...part } : task)));
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    if (saving || !name.trim() || chosen.length === 0) return;
    setSaving(true);
    setError(null);
    try {
      const created = await createProjectFromPlan(
        chatId,
        messageId,
        name.trim(),
        chosen.map((task) => ({ title: task.title.trim(), description: task.description })),
        moveChat,
      );
      void refresh(); // the sidebar list
      emitMascotEvent("project_created");
      onCreated(created, moveChat ? name.trim() : null);
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="plan-title" onClose={onClose} className="plan-dialog">
      <form onSubmit={create}>
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 id="plan-title" className="text-lg font-semibold text-ink">
            Create a project
          </h2>
          <button type="button" aria-label="Close" onClick={() => dialog.current?.close()} className="plan-close">
            <CloseIcon />
          </button>
        </div>
        <div className="space-y-3 px-4 py-3">
          <div>
            <label htmlFor="plan-name" className="mb-1 block text-sm font-medium text-ink">
              Project name
            </label>
            <input id="plan-name" value={name} maxLength={150} onChange={(event) => setName(event.target.value)} className="plan-input" />
          </div>
          <fieldset>
            <legend className="mb-1 text-sm font-medium text-ink">Tasks</legend>
            <ul className="space-y-1">
              {tasks.map((task, index) => (
                <li key={index} className="flex items-center gap-1">
                  <label className="plan-check">
                    <input
                      type="checkbox"
                      checked={task.chosen}
                      onChange={(event) => change(index, { chosen: event.target.checked })}
                      className="size-4 accent-accent"
                    />
                    <span className="sr-only">Include task {index + 1}</span>
                  </label>
                  <input
                    aria-label={`Title of task ${index + 1}`}
                    value={task.title}
                    maxLength={150}
                    onChange={(event) => change(index, { title: event.target.value })}
                    className="plan-input"
                  />
                </li>
              ))}
            </ul>
          </fieldset>
          <label className="plan-move">
            <input type="checkbox" checked={moveChat} onChange={(event) => setMoveChat(event.target.checked)} className="size-4 shrink-0 accent-accent" />
            Move this chat into the project
          </label>
          <p className="text-sm text-ink-muted">The plan is also saved as a note of the project.</p>
          {error && (
            <p role="alert" className="rounded-control border border-danger-line bg-danger-soft px-3 py-2 text-sm text-danger">
              {error}
            </p>
          )}
        </div>
        <div className="flex justify-end gap-2 border-t border-line px-4 py-3">
          <button type="button" onClick={() => dialog.current?.close()} className={buttonClass("secondary")}>
            Cancel
          </button>
          <button type="submit" disabled={saving || !name.trim() || chosen.length === 0} className={buttonClass("primary")}>
            {saving ? "Creating..." : "Create project"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export default function PlanProject(props: Props) {
  const [open, setOpen] = useState(false);
  const { plan } = props;

  if (plan.project_id !== null) {
    return (
      <p className="text-sm text-ink-muted" role="status">
        Project created.{" "}
        <Link href={`/projects/${plan.project_id}`} className="plan-link">
          Open it
        </Link>
      </p>
    );
  }
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={buttonClass("secondary")}>
        <FolderIcon className="size-4" />
        Create project with {plan.tasks.length} tasks
      </button>
      {open && (
        <Dialog
          {...props}
          onCreated={(created, movedAs) => {
            setOpen(false);
            props.onCreated(created, movedAs);
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
