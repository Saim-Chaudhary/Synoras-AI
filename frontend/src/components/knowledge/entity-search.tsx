"use client";

// A search box with suggestions (a "combobox"): type, use the arrow keys, press Enter.

import { useEffect, useState, type KeyboardEvent } from "react";

import TypeMark from "@/components/graph/type-mark";
import { searchEntities, type EntityMatch } from "@/lib/graph";

export default function EntitySearch({ onPick }: { onPick: (entityId: number) => void }) {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<EntityMatch[]>([]);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);

  // Ask a moment after the last key, and ignore answers to older text.
  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      const wanted = query.trim();
      const request = wanted ? searchEntities(wanted) : Promise.resolve([]);
      request.then(
        (found) => {
          if (!current) return;
          setMatches(found);
          setActive(0);
        },
        () => current && setMatches([]),
      );
    }, 200);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query]);

  function choose(match: EntityMatch) {
    setQuery(match.name);
    setOpen(false);
    onPick(match.entity_id);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") return setOpen(false);
    if (!matches.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((i) => (i + step + matches.length) % matches.length);
    }
    if (event.key === "Enter" && open) {
      event.preventDefault();
      choose(matches[active]);
    }
  }

  const show = open && query.trim() !== "";
  return (
    <div className="relative">
      <input
        type="text"
        role="combobox"
        aria-label="Find an entity"
        aria-expanded={show}
        aria-controls="entity-matches"
        aria-activedescendant={show && matches.length ? `entity-match-${active}` : undefined}
        autoComplete="off"
        placeholder="Find an entity"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setOpen(false)}
        className="min-h-10 w-full rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
      />
      {show && (
        <ul
          id="entity-matches"
          role="listbox"
          aria-label="Matching entities"
          className="absolute inset-x-0 top-full z-20 mt-1 max-h-64 overflow-y-auto rounded-card border border-line bg-raised p-1 shadow-soft"
        >
          {matches.map((match, index) => (
            <li
              key={match.entity_id}
              id={`entity-match-${index}`}
              role="option"
              aria-selected={index === active}
              // mousedown, so the choice is made before the input loses focus
              onMouseDown={(event) => {
                event.preventDefault();
                choose(match);
              }}
              className={`flex min-h-10 cursor-pointer items-center justify-between gap-2 rounded-control px-3 text-sm text-ink ${
                index === active ? "bg-surface-hover" : ""
              }`}
            >
              <span className="truncate">{match.name}</span>
              <span className="flex shrink-0 items-center gap-1.5 text-ink-faint">
                <TypeMark type={match.entity_type} />
                {match.entity_type}
              </span>
            </li>
          ))}
          {matches.length === 0 && <li className="px-3 py-2 text-sm text-ink-muted">No match.</li>}
        </ul>
      )}
    </div>
  );
}
