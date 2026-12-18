"use client";

import Link from "next/link";
import { useEffect } from "react";

import { buttonClass } from "@/components/button";
import { PlusIcon } from "@/components/icons";
import { EmptyState, PageFrame, PageHeader } from "@/components/page/page-frame";
import { NoProjectsArt } from "@/components/illustrations/empty-states";
import ProgressBar from "@/components/projects/progress-bar";
import { useProjects } from "@/components/projects/projects-provider";

// The page /projects: all my projects as cards (UC-5). It loads a fresh list every time it opens,
// so the progress shown is up to date after working on tasks.
export default function ProjectsPage() {
  const { projects, status, errorMessage, refresh } = useProjects();

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <PageFrame>
      <PageHeader
        title="Projects"
        description="Each project keeps its own chats, tasks and notes."
        actions={
          <Link href="/projects/new" className={buttonClass("primary")}>
            <PlusIcon className="size-4" />
            New project
          </Link>
        }
      />

      {status === "loading" && (
        <p role="status" className="text-ink-muted">
          Loading projects...
        </p>
      )}

      {status === "error" && (
        <div role="alert" className="max-w-md rounded-card border border-danger-line bg-danger-soft p-4">
          <p className="text-danger">{errorMessage}</p>
          <button type="button" onClick={() => void refresh()} className={buttonClass("secondary", "mt-3")}>
            Try again
          </button>
        </div>
      )}

      {status === "ready" && projects.length === 0 && (
        <EmptyState
          title="No projects yet"
          art={<NoProjectsArt className="h-28 w-auto" />}
        >
          Create a project for a piece of work, such as your thesis. You get a task board, notes, and chats that know what
          the project is about.
          <div>
            <Link href="/projects/new" className={buttonClass("primary", "mt-6")}>
              <PlusIcon className="size-4" />
              Create your first project
            </Link>
          </div>
        </EmptyState>
      )}

      {status === "ready" && projects.length > 0 && (
        <ul className="divide-y divide-line border-y border-line">
          {projects.map((project) => (
            <li key={project.project_id}>
              <Link
                href={`/projects/${project.project_id}`}
                className="-mx-3 grid gap-x-8 gap-y-3 rounded-control px-3 py-5 hover:bg-surface-hover sm:grid-cols-[minmax(0,1fr)_16rem] sm:items-center"
              >
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-semibold text-ink">{project.title}</h2>
                  <p className="mt-0.5 line-clamp-2 text-sm text-ink-muted">{project.description || "No description."}</p>
                </div>
                <div>
                  <ProgressBar progress={project.progress} />
                  <p className="mt-1.5 text-xs text-ink-muted">
                    {project.chat_count} {project.chat_count === 1 ? "chat" : "chats"}
                  </p>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </PageFrame>
  );
}
