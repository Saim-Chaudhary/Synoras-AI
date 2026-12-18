import type { ReactNode } from "react";

// One block of the Account page: a title and a short explanation on the left, the content on the
// right (stacked on a phone). Blocks are separated by a line, not boxed in cards.
export default function Section({
  id,
  title,
  description,
  danger,
  children,
}: {
  id: string;
  title: string;
  description?: ReactNode;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="grid gap-4 border-t border-line py-8 md:grid-cols-[14rem_minmax(0,1fr)] md:gap-10">
      <div>
        <h2 id={id} className={`text-base font-semibold ${danger ? "text-danger" : "text-ink"}`}>
          {title}
        </h2>
        {description && <p className="mt-1 text-sm text-ink-muted">{description}</p>}
      </div>
      <div className="min-w-0 max-w-lg">{children}</div>
    </section>
  );
}
