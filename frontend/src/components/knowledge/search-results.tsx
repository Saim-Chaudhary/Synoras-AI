// The pieces a search found, best first, each with its file, page and similarity.

import type { SearchHit } from "@/lib/documents";

export default function SearchResults({ hits }: { hits: SearchHit[] }) {
  if (hits.length === 0) {
    return (
      <p role="status" className="mt-3 text-sm text-ink-muted">
        Nothing to show. Upload a document and wait until it says Indexed.
      </p>
    );
  }
  return (
    <ol className="mt-4 space-y-3" aria-label="Search results">
      {hits.map((hit) => (
        <li key={hit.chunk_id} className="rounded-card border border-line bg-raised p-4">
          <p className="text-sm font-medium text-ink">
            {hit.file_name}
            {hit.page_no !== null && `, page ${hit.page_no}`}
            <span className="ml-2 font-normal text-ink-faint">similarity {hit.score.toFixed(2)}</span>
          </p>
          <p className="mt-1 whitespace-pre-wrap break-words text-sm text-ink-muted">{hit.text}</p>
        </li>
      ))}
    </ol>
  );
}
