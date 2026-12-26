"use client";

// Files attached from the chat. Each upload starts at once; its status is followed until it is
// indexed. The files join the knowledge base ("Unsorted" unless a collection is chosen), or in a
// project chat the project's documents, and the chat's scope is widened so the next answer can use them.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { getDocument, uploadDocument, uploadProjectDocument } from "@/lib/documents";

import { readScope, writeScope } from "./use-scope";

export type Attachment = {
  key: number;
  name: string;
  documentId: number | null;
  status: "uploading" | "indexing" | "ready" | "failed";
  note: string | null; // why it failed
};

const POLL_MS = 1500;
let keys = 0;

// A new attachment is part of what the chat answers from.
function include(chatId: number | null, documentId: number, collectionId: number | null, projectId: number | null) {
  if (projectId !== null) {
    if (readScope(chatId, true).mode !== "project") writeScope(chatId, { mode: "project" });
    return;
  }
  const scope = readScope(chatId);
  if (scope.mode === "all" || (scope.mode === "collection" && scope.collectionId === collectionId)) return;
  const others = scope.mode === "documents" ? scope.documentIds : [];
  writeScope(chatId, { mode: "documents", documentIds: [...new Set([...others, documentId])] });
}

export function useAttachments(chatId: number | null, projectId: number | null) {
  const [items, setItems] = useState<(Attachment & { chat: number | null })[]>([]);
  const [uploaded, setUploaded] = useState(0); // lets the scope menu reload its list
  const [collectionId, setCollectionId] = useState<number | null>(null);
  const chat = useRef(chatId);
  // A message was sent from a chat that has no number yet: what was attached belongs to the chat
  // it is about to become, not to the next new chat.
  const adopting = useRef(false);
  useEffect(() => {
    chat.current = chatId;
    if (chatId === null || !adopting.current) return;
    adopting.current = false;
    const timer = setTimeout(
      () => setItems((list) => list.map((item) => (item.chat === null ? { ...item, chat: chatId } : item))),
      0,
    );
    return () => clearTimeout(timer);
  }, [chatId]);

  const change = useCallback((key: number, changes: Partial<Attachment>) => {
    setItems((list) => list.map((item) => (item.key === key ? { ...item, ...changes } : item)));
  }, []);

  const add = useCallback(
    async (files: File[]) => {
      for (const file of files) {
        const key = ++keys;
        const where = chat.current;
        setItems((list) => [...list, { key, chat: where, name: file.name, documentId: null, status: "uploading", note: null }]);
        try {
          const document = await (projectId === null ? uploadDocument(file, collectionId) : uploadProjectDocument(projectId, file));
          // the new chat may have got its number while the file was uploading
          include(where ?? chat.current, document.document_id, collectionId, projectId);
          setUploaded((n) => n + 1);
          change(key, { documentId: document.document_id, status: "indexing" });
        } catch (error) {
          change(key, { status: "failed", note: error instanceof ApiError ? error.message : "The upload failed." });
        }
      }
    },
    [change, collectionId, projectId],
  );

  const waiting = items.some((item) => item.status === "indexing");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      for (const item of items) {
        if (item.status !== "indexing" || item.documentId === null) continue;
        getDocument(item.documentId).then(
          (document) => {
            if (document.status === "Indexed") change(item.key, { status: "ready" });
            if (document.status === "Failed") change(item.key, { status: "failed", note: document.failure_reason });
          },
          () => {}, // try again next time
        );
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, items, change]);

  const remove = useCallback((key: number) => setItems((list) => list.filter((item) => item.key !== key)), []);
  // after a message: files that are ready have done their job; the others stay visible
  const clearReady = useCallback(() => {
    if (chat.current === null) adopting.current = true;
    setItems((list) => list.filter((item) => item.status !== "ready"));
  }, []);

  // chips belong to the chat they were attached in
  const visible = items.filter((item) => item.chat === chatId);
  return { items: visible, add, remove, clearReady, uploaded, collectionId, setCollectionId };
}

export type Attachments = ReturnType<typeof useAttachments>;
