// Under a reply from the knowledge base: how it was searched and which sources the answer cites.

import type { Retrieval, ReplySource } from "@/lib/chats";

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

function label(source: ReplySource): string {
  return `[${source.number}] ${source.file_name}${source.page_no === null ? "" : `, page ${source.page_no}`}`;
}

export function retrievalSummary(retrieval: Retrieval): string {
  if (retrieval.mode === "none") return "knowledge base: nothing to search";
  const how =
    retrieval.mode === "graph"
      ? `graph search (${plural(retrieval.entity_count, "entity", "entities")}, ${plural(retrieval.relation_count, "relation", "relations")})`
      : "similarity search";
  const cited = retrieval.sources.filter((s) => s.cited).length;
  return `knowledge base: ${how} · ${cited} of ${plural(retrieval.sources.length, "section", "sections")} cited`;
}

export default function ReplySources({ retrieval }: { retrieval: Retrieval }) {
  const cited = retrieval.sources.filter((s) => s.cited);
  const others = retrieval.sources.filter((s) => !s.cited);
  if (retrieval.sources.length === 0) return null;
  return (
    <div className="rounded-card border border-line bg-raised px-3 py-2 text-sm" data-testid="reply-sources">
      {cited.length > 0 ? (
        <>
          <p className="font-medium text-ink">Sources</p>
          <ul className="mt-1 text-ink-muted">
            {cited.map((source) => (
              <li key={source.number} className="break-words">
                {label(source)}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="text-ink-muted">The answer cites no source.</p>
      )}
      {others.length > 0 && (
        <details className="mt-1">
          <summary className="min-h-10 cursor-pointer py-2 text-ink-faint">
            Also searched ({others.length})
          </summary>
          <ul className="text-ink-faint">
            {others.map((source) => (
              <li key={source.number} className="break-words">
                {label(source)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
