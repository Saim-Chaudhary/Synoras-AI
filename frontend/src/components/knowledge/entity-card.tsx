"use client";

// Everything about one entity: description, documents, connections, source passages, and
// "Ask about this".

import { buttonClass } from "@/components/button";
import TypeMark from "@/components/graph/type-mark";
import type { EntityDetail } from "@/lib/graph";

type Props = {
  detail: EntityDetail;
  onPick: (entityId: number) => void;
  onAsk: (name: string) => void;
};

export default function EntityCard({ detail, onPick, onAsk }: Props) {
  return (
    <section aria-label={`Details of ${detail.name}`} className="rounded-card border border-line bg-raised p-4 text-sm" data-testid="entity-detail">
      <h3 className="break-words text-base font-semibold text-ink">{detail.name}</h3>
      <p className="flex items-center gap-1.5 text-ink-faint">
        <TypeMark type={detail.entity_type} />
        {detail.entity_type}
      </p>
      {detail.description && <p className="mt-2 text-ink-muted">{detail.description}</p>}
      <button type="button" onClick={() => onAsk(detail.name)} className={buttonClass("primary", "mt-3")}>
        Ask about this
      </button>

      <h4 className="mt-4 font-medium text-ink">Mentioned in</h4>
      <ul className="text-ink-muted">
        {detail.mentions.map((m) => (
          <li key={m.document_id} className="break-words">
            {m.file_name}: {m.count} {m.count === 1 ? "passage" : "passages"}
          </li>
        ))}
      </ul>

      <h4 className="mt-4 font-medium text-ink">Connected to</h4>
      {detail.connections.length === 0 && <p className="text-ink-muted">Nothing.</p>}
      <ul>
        {detail.connections.slice(0, 30).map((c, index) => (
          <li key={`${c.entity_id}-${index}`}>
            <button
              type="button"
              onClick={() => onPick(c.entity_id)}
              className="min-h-10 w-full rounded-control px-1 text-left text-ink-muted hover:bg-surface-hover"
            >
              {c.direction === "out" ? "" : "← "}
              {c.relation_type} <span className="text-ink">{c.name}</span>
              {c.linked && <span className="text-ink-faint"> (guessed)</span>}
            </button>
          </li>
        ))}
      </ul>
      {detail.connections.length > 30 && <p className="text-ink-faint">and {detail.connections.length - 30} more</p>}

      <details className="mt-3">
        <summary className="min-h-10 cursor-pointer py-2 font-medium text-ink">Source passages ({detail.sources.length})</summary>
        <ul className="space-y-2">
          {detail.sources.map((s) => (
            <li key={s.chunk_id}>
              <p className="break-words text-ink">
                {s.file_name}
                {s.page_no !== null && `, page ${s.page_no}`}
              </p>
              <p className="whitespace-pre-wrap break-words text-ink-muted">{s.text}</p>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
