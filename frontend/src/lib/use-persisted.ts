"use client";

// A true/false value that is remembered in the browser (for example "sidebar collapsed").
// It works like useState, but survives a page refresh.

import { useCallback, useSyncExternalStore } from "react";

const memory = new Map<string, boolean>(); // used when localStorage is blocked
const listeners = new Set<() => void>();

function read(key: string, fallback: boolean): boolean {
  const remembered = memory.get(key);
  if (remembered !== undefined) return remembered;
  try {
    const stored = window.localStorage.getItem(key);
    if (stored === "1") return true;
    if (stored === "0") return false;
  } catch {
    // storage blocked: use the fallback
  }
  return fallback;
}

function subscribe(callback: () => void): () => void {
  listeners.add(callback);
  return () => {
    listeners.delete(callback);
  };
}

// For code outside a component. Always change a value through here, never through localStorage
// directly: the copy kept in memory would otherwise still hold the old value.
export function readPersistedBoolean(key: string, fallback: boolean): boolean {
  return read(key, fallback);
}

export function writePersistedBoolean(key: string, value: boolean): void {
  memory.set(key, value);
  try {
    window.localStorage.setItem(key, value ? "1" : "0");
  } catch {
    // storage blocked: the value lives only until the page is closed
  }
  listeners.forEach((listener) => listener());
}

export function usePersistedBoolean(
  key: string,
  fallback: boolean,
): [boolean, (value: boolean) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => read(key, fallback),
    () => fallback, // what the server renders
  );

  const setValue = useCallback((next: boolean) => writePersistedBoolean(key, next), [key]);

  return [value, setValue];
}

// The same for a short text (for example the chat's document scope).
const strings = new Map<string, string>();

export function readPersistedString(key: string, fallback: string): string {
  const remembered = strings.get(key);
  if (remembered !== undefined) return remembered;
  try {
    return window.localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

export function writePersistedString(key: string, value: string): void {
  strings.set(key, value);
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // storage blocked: the value lives only until the page is closed
  }
  listeners.forEach((listener) => listener());
}

export function usePersistedString(key: string, fallback: string): [string, (value: string) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => readPersistedString(key, fallback),
    () => fallback,
  );
  const setValue = useCallback((next: string) => writePersistedString(key, next), [key]);
  return [value, setValue];
}
