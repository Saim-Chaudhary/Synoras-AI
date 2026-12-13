"use client";

// Draws the graph with Cytoscape.js and the fcose layout (decisions A20, A44).
// The library draws on a canvas, so it cannot use CSS classes: it gets the color VALUES of the
// --graph-* tokens in globals.css, and gets them again when the theme changes.
// No animation: layouts are computed at once and highlights are instant color changes.
//
// Labels: on a large graph only the important entities are named until you zoom in or point at one.

import type { Core, ElementDefinition, LayoutOptions, StylesheetJson } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import { subscribeTheme } from "@/lib/theme";

import { TYPE_SHAPES, TYPES, typeToken } from "./graph-types";
import TypeMark from "./type-mark";

export type CanvasNode = { id: number; name: string; type: string; importance?: number };
export type CanvasEdge = { id: number; source: number; target: number; label: string; linked?: boolean };
export type CanvasDocument = { id: number; name: string };
export type CanvasMention = { document: number; entity: number };
export type Highlight = { seeds: number[]; nodes: number[]; edges: number[] } | null;

type Props = {
  nodes: CanvasNode[];
  edges: CanvasEdge[];
  documents?: CanvasDocument[];
  mentions?: CanvasMention[];
  highlight?: Highlight;
  selected: number | null;
  onSelect: (entityId: number | null) => void;
  className?: string;
  floatingLegend?: boolean; // show the types present in a corner of the drawing
};

// Show the whole graph, but never blow a few nodes up to fill the box.
function fitView(instance: Core): void {
  instance.fit(undefined, 24);
  if (instance.zoom() > 1.2) {
    instance.zoom(1.2);
    instance.center();
  }
}

const ALWAYS_LABEL = 40; // up to this many entities, every one is named
const READABLE_ZOOM = 1.1; // from this zoom on, every one is named

function styles(): StylesheetJson {
  const css = getComputedStyle(document.documentElement);
  const token = (name: string) => css.getPropertyValue(name).trim();
  return [
    {
      selector: "node",
      style: {
        label: "data(name)",
        "font-family": getComputedStyle(document.body).fontFamily,
        width: 22,
        height: 22,
        color: token("--graph-label"),
        "font-size": 10,
        "min-zoomed-font-size": 6,
        "text-valign": "bottom",
        "text-margin-y": 3,
        "text-wrap": "ellipsis",
        "text-max-width": "110px",
        "text-outline-color": token("--graph-ground"), // a halo, so a name stays readable over lines
        "text-outline-width": 2,
        shape: "ellipse",
        "background-color": token("--graph-other"),
      },
    },
    ...TYPES.map((type) => ({
      selector: `node[type = "${type}"]`,
      style: { shape: TYPE_SHAPES[type].canvas, "background-color": token(typeToken(type)) },
    })),
    {
      selector: 'node[type = "Document"]',
      style: { shape: TYPE_SHAPES.Document.canvas, "background-color": token("--graph-document"), width: 20, height: 26 },
    },
    {
      selector: "edge",
      style: {
        width: 1,
        "curve-style": "haystack" as const, // the cheapest line to draw
        "line-color": token("--graph-edge"),
        color: token("--graph-label"),
        "font-size": 8,
        "min-zoomed-font-size": 7,
        "text-rotation": "autorotate" as const,
        "text-background-color": token("--graph-ground"),
        "text-background-opacity": 1,
      },
    },
    {
      selector: "edge.directed",
      style: {
        "curve-style": "bezier" as const,
        "target-arrow-shape": "triangle" as const,
        "arrow-scale": 0.7,
        "target-arrow-color": token("--graph-edge"),
      },
    },
    { selector: "edge.guessed", style: { "line-style": "dashed" as const } },
    { selector: "edge.mention", style: { "line-style": "dotted" as const } },
    { selector: "node.quiet", style: { "text-opacity": 0 } },
    { selector: "node.hover", style: { "text-opacity": 1, "z-index": 10 } },
    { selector: "edge.near", style: { label: "data(label)", width: 2 } },
    { selector: ".dim", style: { opacity: 0.25 } },
    { selector: "node.lit", style: { "border-width": 3, "border-color": token("--graph-highlight"), "text-opacity": 1 } },
    { selector: "node.seed", style: { width: 32, height: 32, "border-width": 5, "font-weight": "bold" as const } },
    {
      selector: "edge.lit",
      style: { width: 2.5, label: "data(label)", "line-color": token("--graph-highlight"), "target-arrow-color": token("--graph-highlight") },
    },
    {
      selector: "node:selected",
      style: { "border-width": 4, "border-color": token("--graph-label"), "text-opacity": 1, opacity: 1 },
    },
  ];
}

export default function GraphCanvas({
  nodes,
  edges,
  documents,
  mentions,
  highlight = null,
  selected,
  onSelect,
  className = "",
  floatingLegend = false,
}: Props) {
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const select = useRef(onSelect);
  const [ready, setReady] = useState(false);
  const [counts, setCounts] = useState({ nodes: 0, edges: 0, lit: 0 });

  useEffect(() => {
    select.current = onSelect;
  });

  // Create the drawing once. The libraries are only loaded in the browser, when first needed.
  useEffect(() => {
    let cancelled = false;
    let observer: ResizeObserver | null = null;
    let unsubscribe = () => {};
    void Promise.all([import("cytoscape"), import("cytoscape-fcose")]).then(([library, fcose]) => {
      if (cancelled || !box.current) return;
      const cytoscape = library.default;
      cytoscape.use(fcose.default);
      const instance = cytoscape({ container: box.current, style: styles(), minZoom: 0.08, maxZoom: 3 });
      instance.on("tap", "node", (event) => {
        const id = String(event.target.id());
        if (id.startsWith("n")) select.current(Number(id.slice(1)));
      });
      instance.on("tap", (event) => {
        if (event.target === instance) select.current(null);
      });
      instance.on("mouseover", "node", (event) => {
        event.target.addClass("hover");
        event.target.connectedEdges().addClass("near");
      });
      instance.on("mouseout", "node", (event) => {
        event.target.removeClass("hover");
        event.target.connectedEdges().removeClass("near");
      });
      // Names of the less important entities appear when zoomed in.
      let close = false;
      instance.on("zoom", () => {
        const now = instance.zoom() >= READABLE_ZOOM;
        if (now === close) return;
        close = now;
        instance.nodes("[?minor]").toggleClass("quiet", !close);
      });
      observer = new ResizeObserver(() => {
        instance.resize();
        fitView(instance);
      });
      observer.observe(box.current);
      unsubscribe = subscribeTheme(() => instance.style(styles()));
      cy.current = instance;
      setReady(true);
    });
    return () => {
      cancelled = true;
      observer?.disconnect();
      unsubscribe();
      cy.current?.destroy();
      cy.current = null;
    };
  }, []);

  // Add and remove elements; lay out again only when something changed.
  useEffect(() => {
    const instance = cy.current;
    if (!ready || !instance) return;
    const important = new Set(
      [...nodes].sort((a, b) => (b.importance ?? 0) - (a.importance ?? 0)).slice(0, 25).map((n) => n.id),
    );
    const minor = (id: number) => nodes.length > ALWAYS_LABEL && !important.has(id);
    const directed = nodes.length <= 200 ? "directed" : "";

    const wanted = new Map<string, ElementDefinition>();
    for (const node of nodes) {
      const type = (TYPES as readonly string[]).includes(node.type) ? node.type : "Other";
      wanted.set(`n${node.id}`, {
        group: "nodes",
        data: { id: `n${node.id}`, name: node.name, type, minor: minor(node.id) },
      });
    }
    for (const document of documents ?? []) {
      wanted.set(`d${document.id}`, { group: "nodes", data: { id: `d${document.id}`, name: document.name, type: "Document" } });
    }
    for (const edge of edges) {
      if (!wanted.has(`n${edge.source}`) || !wanted.has(`n${edge.target}`)) continue;
      wanted.set(`e${edge.id}`, {
        group: "edges",
        data: { id: `e${edge.id}`, source: `n${edge.source}`, target: `n${edge.target}`, label: edge.label },
        classes: `${directed} ${edge.linked ? "guessed" : ""}`,
      });
    }
    for (const mention of mentions ?? []) {
      const id = `m${mention.document}-${mention.entity}`;
      if (!wanted.has(`d${mention.document}`) || !wanted.has(`n${mention.entity}`)) continue;
      wanted.set(id, {
        group: "edges",
        data: { id, source: `d${mention.document}`, target: `n${mention.entity}`, label: "mentions" },
        classes: "mention",
      });
    }

    let changed = false;
    instance.batch(() => {
      instance.elements().forEach((element) => {
        if (!wanted.has(element.id())) {
          element.remove();
          changed = true;
        }
      });
      const missing = [...wanted.values()].filter((e) => instance.getElementById(String(e.data.id)).empty());
      if (missing.length) {
        instance.add(missing);
        changed = true;
      }
      instance.nodes("[?minor]").toggleClass("quiet", instance.zoom() < READABLE_ZOOM);
    });
    if (changed) {
      const options = {
        name: "fcose",
        animate: false,
        quality: nodes.length > 400 ? "draft" : "default",
        randomize: true,
        nodeSeparation: 75,
      } as unknown as LayoutOptions;
      instance.layout(options).run();
      fitView(instance);
    }
  }, [ready, nodes, edges, documents, mentions]);

  // Light up what an answer used and fade the rest.
  useEffect(() => {
    const instance = cy.current;
    if (!ready || !instance) return;
    instance.batch(() => {
      instance.elements().removeClass("dim lit seed");
      if (highlight && highlight.nodes.length) {
        instance.elements().addClass("dim");
        for (const id of highlight.nodes) instance.getElementById(`n${id}`).removeClass("dim").addClass("lit");
        for (const id of highlight.seeds) instance.getElementById(`n${id}`).removeClass("dim").addClass("lit seed");
        for (const id of highlight.edges) instance.getElementById(`e${id}`).removeClass("dim").addClass("lit");
      }
    });
    setCounts({ nodes: instance.nodes().length, edges: instance.edges().length, lit: instance.$(".lit").length });
  }, [ready, nodes, edges, documents, mentions, highlight]);

  useEffect(() => {
    const instance = cy.current;
    if (!ready || !instance) return;
    instance.elements().unselect();
    if (selected !== null) instance.getElementById(`n${selected}`).select();
  }, [ready, selected, nodes]);

  const present = [...TYPES.filter((type) => nodes.some((node) => node.type === type)), ...(documents?.length ? ["Document"] : [])];

  function zoom(factor: number) {
    const instance = cy.current;
    if (!instance) return;
    instance.zoom({ level: instance.zoom() * factor, renderedPosition: { x: instance.width() / 2, y: instance.height() / 2 } });
  }

  return (
    <div className={`relative flex min-h-0 flex-col ${className}`}>
      <div
        ref={box}
        role="img"
        aria-label={`Knowledge graph with ${counts.nodes} nodes and ${counts.edges} links`}
        data-testid="graph-canvas"
        data-nodes={counts.nodes}
        data-edges={counts.edges}
        data-lit={counts.lit}
        className="dot-grid min-h-0 flex-1 overflow-hidden rounded-card border border-line"
      />
      {floatingLegend && present.length > 0 && (
        <ul
          aria-label="Entity types"
          className="pointer-events-none absolute bottom-3 left-3 flex max-w-[calc(100%-13rem)] flex-wrap gap-x-3 gap-y-1 rounded-card border border-line bg-raised px-3 py-2 text-xs text-ink shadow-soft max-sm:hidden"
        >
          {present.map((type) => (
            <li key={type} className="flex items-center gap-1.5">
              <TypeMark type={type} />
              {type}
            </li>
          ))}
        </ul>
      )}
      <div className="absolute bottom-3 right-3 flex gap-1 rounded-card border border-line bg-raised p-1 shadow-soft">
        <button type="button" onClick={() => cy.current && fitView(cy.current)} className={buttonClass("quiet", "!px-3")}>
          Fit
        </button>
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1.3)} className={buttonClass("quiet", "!min-w-10 !px-3")}>
          +
        </button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / 1.3)} className={buttonClass("quiet", "!min-w-10 !px-3")}>
          -
        </button>
      </div>
    </div>
  );
}
