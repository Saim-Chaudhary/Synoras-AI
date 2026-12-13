"use client";

// The Search tab: which passages are closest in meaning to your words (no answer is written).

import { useState, type FormEvent } from "react";

import { buttonClass } from "@/components/button";
import { ApiError } from "@/lib/api";
import { searchDocuments, type SearchHit } from "@/lib/documents";

import SearchResults from "./search-results";

export default function SearchTab() {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    if (!query.trim() || searching) return;
    setSearching(true);
    setError(null);
    try {
      setHits(await searchDocuments(query.trim()));
    } catch (problem) {
      setHits(null);
      setError(problem instanceof ApiError ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl py-2">
      <h2 className="text-xl font-bold text-ink">Search inside your documents</h2>
      <p className="mt-1 text-sm text-ink-muted">
        Finds the passages closest in meaning, in all your documents. No answer is written.
      </p>
      <form onSubmit={onSearch} className="mt-4 flex flex-wrap gap-2">
        <input
          type="search"
          aria-label="Search your documents"
          value={query}
          maxLength={1000}
          onChange={(event) => setQuery(event.target.value)}
          className="min-h-11 min-w-0 flex-1 basis-56 rounded-control border border-line-strong bg-raised px-3 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40"
        />
        <button type="submit" disabled={searching || !query.trim()} className={buttonClass("primary", "!min-h-11")}>
          {searching ? "Searching..." : "Search"}
        </button>
      </form>
      {error && (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      )}
      {hits && <SearchResults hits={hits} />}
    </div>
  );
}
