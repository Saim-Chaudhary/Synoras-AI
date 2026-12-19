// Under a reply that searched the web: the pages it could use, and exactly what was searched.
// (A Task mode answer already ends with its own Sources list, so it only shows the query.)

import type { WebInfo } from "@/lib/web";

export default function WebSources({ web, chips }: { web: WebInfo; chips: boolean }) {
  if (web.queries.length === 0) return null;
  return (
    <div className="space-y-1" data-testid="web-sources">
      {chips && web.results.length > 0 && (
        <ul className="web-chips" aria-label="Web sources">
          {web.results.map((result) => (
            <li key={result.url} className="min-w-0 max-w-full">
              <a href={result.url} target="_blank" rel="noopener noreferrer" className="web-chip">
                <span className="shrink-0 font-semibold text-accent">[{result.number}]</span>
                <span className="truncate">{result.title}</span>
                <span className="shrink-0 text-ink-faint">{result.domain}</span>
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </li>
          ))}
        </ul>
      )}
      <details className="web-query">
        <summary>
          Searched the web for: {web.queries[0]}
          {web.queries.length > 1 && ` (+${web.queries.length - 1} more)`}
        </summary>
        <ul>
          {web.queries.map((query) => (
            <li key={query} className="break-words">
              {query}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
