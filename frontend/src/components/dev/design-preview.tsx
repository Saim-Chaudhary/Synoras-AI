"use client";

// The design page: the tokens with their contrast numbers, the fonts and the base controls, drawn
// with the same components and classes as the app. The theme button is the app's own.

import { useSyncExternalStore } from "react";

import ThemeToggle from "@/components/app-shell/theme-toggle";
import { buttonClass } from "@/components/button";
import TypeMark from "@/components/graph/type-mark";
import { TYPES } from "@/components/graph/graph-types";
import TextAreaField from "@/components/textarea-field";
import TextField from "@/components/text-field";
import { getServerTheme, getTheme, subscribeTheme } from "@/lib/theme";

import MascotGallery from "./mascot-gallery";

type Row = { fg: string; bg: string; min: number; ratio: number; pass: boolean };
type Report = { theme: string; tokens: Record<string, string>; rows: Row[] }[];

const ignore = () => {};

export default function DesignPreview({ report }: { report: Report }) {
  const theme = useSyncExternalStore(subscribeTheme, getTheme, getServerTheme);
  const current = report.find((set) => set.theme === theme)!;
  const colors = Object.entries(current.tokens).filter(([name]) => name !== "elevation");

  return (
    <main className="mx-auto max-w-4xl space-y-10 px-4 py-8 sm:px-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-ink">Synoras design (development only)</h1>
          <p className="mt-1 text-ink-muted">Tokens, fonts and base controls, as the app uses them.</p>
        </div>
        <ThemeToggle />
      </header>

      <section>
        <h2 className="text-xl font-bold text-ink">Fonts</h2>
        <p className="mt-2 font-display text-2xl font-bold text-ink">Bricolage Grotesque: titles and headings</p>
        <p className="mt-1 text-ink">Figtree: the interface, forms, tables and your own messages.</p>
        <p className="mt-1 font-reply text-[17px] leading-7 text-ink">Newsreader: the prose of the assistant&apos;s replies, with *italic*: <em>like this</em>.</p>
        <p className="mt-1 font-mono text-xs text-ink-muted">JetBrains Mono: Small cloud · Low · 1.8 s · $0.00004</p>
      </section>

      <section>
        <h2 className="text-xl font-bold text-ink">Controls</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {(["primary", "secondary", "quiet", "danger"] as const).map((variant) => (
            <button key={variant} type="button" className={buttonClass(variant)}>
              {variant}
            </button>
          ))}
          <button type="button" disabled className={buttonClass("primary")}>
            disabled
          </button>
        </div>
        <div className="mt-2 grid gap-4 sm:grid-cols-2">
          <TextField id="design-name" label="Name" value="" onChange={ignore} hint="A hint under the field." />
          <TextField id="design-wrong" label="Wrong value" value="name@" onChange={ignore} error="Enter a full email address." />
        </div>
        <TextAreaField id="design-text" label="Description" value="" onChange={ignore} optional />
      </section>

      <section>
        <h2 className="text-xl font-bold text-ink">Graph node types</h2>
        <ul className="dot-grid mt-3 flex flex-wrap gap-x-4 gap-y-2 rounded-card border border-line p-4 text-sm text-ink">
          {[...TYPES, "Document"].map((type) => (
            <li key={type} className="flex items-center gap-1.5">
              <TypeMark type={type} />
              {type}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2 className="text-xl font-bold text-ink">Pebble</h2>
        <div className="mt-3">
          <MascotGallery />
        </div>
      </section>

      <section>
        <h2 className="text-xl font-bold text-ink">Tokens and contrast ({theme})</h2>
        <ul className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
          {colors.map(([name, value]) => (
            <li key={name} className="flex items-center gap-2 text-xs text-ink">
              <span className="size-8 shrink-0 rounded-control border border-line" style={{ background: `var(--${name})` }} />
              <span className="min-w-0">
                <b className="block truncate">{name}</b>
                <span className="block truncate font-mono text-ink-muted">{value}</span>
              </span>
            </li>
          ))}
        </ul>
        <p role="status" className="mt-4 text-sm font-semibold text-ink">
          {report.map((set) => `${set.theme}: ${set.rows.filter((r) => r.pass).length} of ${set.rows.length} pass`).join(" · ")}
        </p>
        <details className="mt-2">
          <summary className="min-h-10 cursor-pointer py-2 text-sm text-accent">Show every pair</summary>
          <table className="w-full max-w-xl text-left text-xs text-ink">
            <thead>
              <tr className="text-ink-muted">
                <th className="py-1">Foreground</th>
                <th>Background</th>
                <th>Ratio</th>
                <th>Needed</th>
              </tr>
            </thead>
            <tbody>
              {current.rows.map((row) => (
                <tr key={`${row.fg}-${row.bg}`} className="border-t border-line">
                  <td className="py-1">{row.fg}</td>
                  <td>{row.bg}</td>
                  <td className="font-mono">
                    {row.ratio.toFixed(2)} {row.pass ? "" : "FAIL"}
                  </td>
                  <td className="font-mono">{row.min}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </section>
    </main>
  );
}
