// Checks the contrast of the design tokens in src/app/globals.css (WCAG 2.1).
// Run from frontend/:   node scripts/contrast.mjs        (add --all to print every pair)
// Text needs 4.5:1. Control edges, the focus ring and graph marks need 3:1.
// The /dev/design page imports contrastReport(), so it shows the same numbers.

// The light theme is the ":root" blocks; the dark theme is those plus the [data-theme="dark"] blocks.
const SETS = [
  { theme: "light", selectors: [":root"] },
  { theme: "dark", selectors: [":root", '[data-theme="dark"]'] },
];

const PAGES = ["canvas", "sidebar", "surface", "raised", "surface-hover"];
const GRAPH = ["person", "organization", "concept", "method", "technology", "place", "event", "other", "document", "highlight", "edge"];
const on = (foregrounds, backgrounds, min) => foregrounds.flatMap((fg) => backgrounds.map((bg) => [fg, bg, min]));

const PAIRS = [
  ...on(["ink", "ink-muted", "ink-faint"], PAGES, 4.5),
  ...on(["accent"], [...PAGES, "accent-soft"], 4.5),
  ...on(["accent-ink"], ["accent", "accent-hover"], 4.5),
  ...on(["ink"], ["accent-soft", "live-soft", "danger-soft", "success-soft"], 4.5),
  ...on(["ink-muted"], ["accent-soft", "live-soft", "danger-soft"], 4.5),
  ...on(["live-ink"], ["live"], 4.5),
  ...on(["danger"], ["canvas", "sidebar", "raised", "surface-hover", "danger-soft"], 4.5),
  ...on(["canvas"], ["danger", "ink"], 4.5),
  ...on(["success"], ["canvas", "raised", "success-soft"], 4.5),
  ...on(["on-panel"], ["panel"], 4.5),
  ...on(["panel-teal", "panel-live"], ["panel"], 3),
  ...on(["line-strong"], ["canvas", "sidebar", "surface", "raised"], 3),
  ...on(["focus"], PAGES, 3),
  ...on(["live"], PAGES, 3),
  ...on(GRAPH.map((n) => `graph-${n}`), ["canvas"], 3),
];

// All "--name: value" pairs of every top-level block with one of these selectors, in file order.
/** @returns {Record<string, string>} */
function readTokens(css, selectors) {
  const lines = css.replace(/\r\n/g, "\n").replace(/\/\*[\s\S]*?\*\//g, "").split("\n");
  /** @type {Record<string, string>} */
  const tokens = {};
  for (const selector of selectors) {
    let inside = false;
    for (const line of lines) {
      if (line === `${selector} {`) inside = true;
      else if (line === "}") inside = false;
      else if (inside) {
        const found = line.match(/^\s*--([\w-]+):\s*([^;]+);/);
        if (found) tokens[found[1]] = found[2].trim();
      }
    }
  }
  return tokens;
}

// Turns "#rrggbb", "var(--x)" or "color-mix(in srgb, var(--a) 10%, var(--b))" into [r, g, b].
function toRgb(value, tokens) {
  if (value === undefined) throw new Error("A token in PAIRS does not exist in globals.css");
  if (value.startsWith("#")) return [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16));
  const variable = value.match(/^var\(--([\w-]+)\)$/);
  if (variable) return toRgb(tokens[variable[1]], tokens);
  const mix = value.match(/^color-mix\(in srgb, (.+?) (\d+)%, (.+)\)$/);
  if (mix) {
    const [a, b] = [toRgb(mix[1], tokens), toRgb(mix[3], tokens)];
    const share = Number(mix[2]) / 100;
    return a.map((channel, i) => channel * share + b[i] * (1 - share));
  }
  throw new Error(`Cannot read the colour "${value}"`);
}

function luminance(rgb) {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrastReport(css) {
  return SETS.map(({ theme, selectors }) => {
    const tokens = readTokens(css, selectors);
    const rows = PAIRS.map(([fg, bg, min]) => {
      const a = luminance(toRgb(`var(--${fg})`, tokens));
      const b = luminance(toRgb(`var(--${bg})`, tokens));
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      return { fg, bg, min, ratio: Math.floor(ratio * 100) / 100, pass: ratio >= min };
    });
    return { theme, tokens, rows };
  });
}

// Only when started from the command line (not when the preview page imports it).
if (process.argv[1]?.endsWith("contrast.mjs")) {
  const { readFileSync } = await import("node:fs");
  const { join, dirname } = await import("node:path");
  const css = readFileSync(join(dirname(process.argv[1]), "..", "src", "app", "globals.css"), "utf8");
  let failed = 0;
  for (const { theme, rows } of contrastReport(css)) {
    const bad = rows.filter((row) => !row.pass);
    failed += bad.length;
    console.log(`\n${theme}: ${rows.length} pairs, ${bad.length} failing`);
    for (const min of [4.5, 3]) {
      const lowest = rows.filter((r) => r.min === min).sort((x, y) => x.ratio - y.ratio)[0];
      console.log(`  lowest at ${min}:1 is ${lowest.ratio} (${lowest.fg} on ${lowest.bg})`);
    }
    for (const row of process.argv.includes("--all") ? rows : bad) {
      console.log(`  ${row.pass ? "ok  " : "FAIL"} ${row.fg} on ${row.bg}: ${row.ratio} (needs ${row.min})`);
    }
  }
  process.exit(failed ? 1 : 0);
}
