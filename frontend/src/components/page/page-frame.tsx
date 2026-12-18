import type { ReactNode } from "react";

// The frame every page inside the app shell uses, so all pages have the same width, the same
// side space and the same start. (The chat screen has its own layout.)
export function PageFrame({ children, width = "default" }: { children: ReactNode; width?: "default" | "narrow" | "wide" }) {
  return (
    <div className={`mx-auto w-full px-4 pb-16 pt-8 sm:px-8 ${width === "narrow" ? "max-w-4xl" : width === "wide" ? "max-w-6xl" : "max-w-5xl"}`}>{children}</div>
  );
}

// The top of a page: a large title, one line of explanation, and the main actions on the right.
export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode; // a small line above the title (for example a "back" link)
}) {
  return (
    <header className="pb-6">
      {eyebrow}
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 max-w-2xl">
          <h1 className="break-words text-3xl font-bold text-ink">{title}</h1>
          {description && <div className="mt-1.5 text-ink-muted">{description}</div>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}

// An empty list: no box, just a calm message between two lines.
export function EmptyState({ title, children, art }: { title: string; children?: ReactNode; art?: ReactNode }) {
  return (
    <div className="flex flex-col items-center border-y border-line px-6 py-14 text-center">
      {art}
      <h2 className="mt-3 text-lg font-semibold text-ink">{title}</h2>
      {children && <div className="mt-1.5 max-w-md text-ink-muted">{children}</div>}
    </div>
  );
}
