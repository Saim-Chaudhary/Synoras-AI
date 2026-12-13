"use client";

// The attached files above the message box, with their status.

import { useEffect, useState } from "react";

import { CloseIcon } from "@/components/icons";
import { listCollections, type CollectionSummary } from "@/lib/collections";

import type { Attachments } from "./use-attachments";

const STATUS = { uploading: "uploading", indexing: "indexing", ready: "ready", failed: "failed" };

export default function AttachmentChips({ attachments }: { attachments: Attachments }) {
  const { items, remove, collectionId, setCollectionId } = attachments;
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const any = items.length > 0;

  useEffect(() => {
    if (any) listCollections().then((list) => setCollections(list.collections), () => {});
  }, [any]);

  if (!any) return null;
  return (
    <div className="mb-2 space-y-1" data-testid="attachments">
      <ul aria-live="polite" className="flex flex-wrap gap-2">
        {items.map((item) => (
          <li
            key={item.key}
            className={`flex max-w-full items-center gap-2 rounded-full border pl-3 text-sm ${
              item.status === "failed" ? "border-danger-line bg-danger-soft text-danger" : "border-line bg-sidebar text-ink"
            }`}
          >
            <span className="max-w-[12rem] truncate" title={item.name}>
              {item.name}
            </span>
            <span className={item.status === "ready" ? "text-accent" : "text-ink-muted"}>{STATUS[item.status]}</span>
            <button
              type="button"
              aria-label={`Hide ${item.name}`}
              title="Hide (the file stays in your knowledge base)"
              onClick={() => remove(item.key)}
              className="inline-flex size-10 items-center justify-center rounded-full hover:bg-surface-hover"
            >
              <CloseIcon className="size-4" />
            </button>
          </li>
        ))}
      </ul>
      {items.map(
        (item) =>
          item.note && (
            <p key={item.key} className="text-sm text-danger">
              {item.name}: {item.note}
            </p>
          ),
      )}
      {items.some((item) => item.status === "uploading" || item.status === "indexing") && (
        <p className="text-sm text-ink-muted">Not ready yet: an answer sent now cannot use the new file.</p>
      )}
      {collections.length > 0 && (
        <label className="inline-flex items-center gap-2 text-sm text-ink-muted">
          Next files go to
          <select
            value={collectionId ?? ""}
            onChange={(event) => setCollectionId(event.target.value ? Number(event.target.value) : null)}
            className="min-h-10 rounded-control border border-line-strong bg-raised px-2 text-sm text-ink"
          >
            <option value="">Unsorted</option>
            {collections.map((c) => (
              <option key={c.collection_id} value={c.collection_id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
