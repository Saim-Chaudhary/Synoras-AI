"use client";

// Draws the graph with Cytoscape.js (the one approved graph library, decisions A20).
// The library draws on a canvas, so it cannot use CSS classes: it gets the color VALUES of the
// --graph-* tokens in globals.css, and gets them again when the theme changes.
// No animation: layouts are computed at once and highlights are instant color changes.

import type { Core, ElementDefinition, StylesheetJson } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/button";
import { subscribeTheme } from "@/lib/theme";

import { TYPES, typeToken } from "./graph-types";

export type CanvasNode = { id: number; name: string; type: string };
export type CanvasEdge = { id: number; source: number; target: number; label: string };
export type Highlight = { seeds: number[]; nodes: number[]; edges: number[] } | null;

type Props = {
  nodes: CanvasNode[];
  edges: CanvasEdge[];
  highlight: Highlight;
  selected: number | null;
  onSelect: (entityId: number | null) => void;
  className?: string;
};

function styles(): StylesheetJson {
  const css = getComputedStyle(document.documentElement);
  const token = (name: string) => css.getPropertyValue(name).trim();
  return [
    {
      selector: "node",
      style: {
        label: "data(name)",
        width: 22,
        height: 22,
        color: token("--graph-label"),
        "font-size": 10,
        "min-zoomed-font-size": 7, // labels too small to read are not drawn (faster when large)
        "text-valign": "bottom",
        "text-margin-y": 3,
        "text-wrap": "ellipsis",
        "text-max-width": "110px",
        "background-color": token("--graph-other"),
      },
    },
    ...TYPES.map((type) => ({
      selector: `node[type = "${type}"]`,
      style: { "background-color": token(typeToken(type)) },
    })),
    {
      selector: "edge",
      style: {
        width: 1,
        "curve-style": "bezier" as const,
        "target-arrow-shape": "triangle" as const,
        "arrow-scale": 0.7,
        "line-color": token("--graph-edge"),
        "target-arrow-color": token("--graph-edge"),
        color: token("--graph-label"),
        "font-size": 8,
        "min-zoomed-font-size": 7,
        "text-rotation": "autorotate" as const,
        "text-background-color": token("--graph-ground"),
        "text-background-opacity": 1,
      },
    },
    { selector: ".dim", style: { opacity: 0.25 } },
    { selector: "node.lit", style: { "border-width": 3, "border-color": token("--graph-highlight") } },
    { selector: "node.seed", style: { width: 32, height: 32, "border-width": 5, "font-weight": "bold" as const } },
    {
      selector: "edge.lit",
      style: {
        width: 2.5,
        label: "data(label)",
        "line-color": token("--graph-highlight"),
        "target-arrow-color": token("--graph-highlight"),
      },
    },
    { selector: "node:selected", style: { "border-width": 4, "border-color": token("--graph-label"), opacity: 1 } },
  ];
}

export default function GraphCanvas({ nodes, edges, highlight, selected, onSelect, className = "" }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const select = useRef(onSelect);
  const [ready, setReady] = useState(false);
  const [counts, setCounts] = useState({ nodes: 0, edges: 0, lit: 0 });

  useEffect(() => {
    select.current = onSelect;
  });

  // Create the drawing once. The library is only loaded in the browser, when first needed.
  useEffect(() => {
    let cancelled = false;
    let observer: ResizeObserver | null = null;
    let unsubscribe = () => {};
    void import("cytoscape").then(({ default: cytoscape }) => {
      if (cancelled || !box.current) return;
      const instance = cytoscape({ container: box.current, style: styles(), minZoom: 0.15, maxZoom: 3 });
      instance.on("tap", "node", (event) => select.current(Number(event.target.id().slice(1))));
      instance.on("tap", (event) => {
        if (event.target === instance) select.current(null);
      });
      observer = new ResizeObserver(() => {
        instance.resize(); // the side panel slides in, so the size is not known at once
        instance.fit(undefined, 24);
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
    const wanted = new Map<string, ElementDefinition>();
    for (const node of nodes) {
      const type = (TYPES as readonly string[]).includes(node.type) ? node.type : "Other";
      wanted.set(`n${node.id}`, { group: "nodes", data: { id: `n${node.id}`, name: node.name, type } });
    }
    for (const edge of edges) {
      if (!wanted.has(`n${edge.source}`) || !wanted.has(`n${edge.target}`)) continue;
      wanted.set(`e${edge.id}`, {
        group: "edges",
        data: { id: `e${edge.id}`, source: `n${edge.source}`, target: `n${edge.target}`, label: edge.label },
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
    });
    if (changed) {
      // A large graph gets far fewer layout steps: slightly less tidy, much faster.
      const large = nodes.length > 150;
      instance
        .layout({ name: "cose", animate: false, nodeDimensionsIncludeLabels: !large, numIter: large ? 150 : 1000 })
        .run();
      instance.fit(undefined, 24);
    }
  }, [ready, nodes, edges]);

  // Light up what the answer used and fade the rest.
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
  }, [ready, nodes, edges, highlight]);

  useEffect(() => {
    const instance = cy.current;
    if (!ready || !instance) return;
    instance.elements().unselect();
    if (selected !== null) instance.getElementById(`n${selected}`).select();
  }, [ready, selected, nodes]);

  function zoom(factor: number) {
    const instance = cy.current;
    if (!instance) return;
    instance.zoom({ level: instance.zoom() * factor, renderedPosition: { x: instance.width() / 2, y: instance.height() / 2 } });
  }

  return (
    <div className={`flex min-h-0 flex-col ${className}`}>
      <div className="flex shrink-0 gap-1">
        <button type="button" onClick={() => cy.current?.fit(undefined, 24)} className={buttonClass("secondary", "!px-3")}>
          Fit
        </button>
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1.3)} className={buttonClass("secondary", "!min-w-10 !px-3")}>
          +
        </button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / 1.3)} className={buttonClass("secondary", "!min-w-10 !px-3")}>
          -
        </button>
      </div>
      <div
        ref={box}
        role="img"
        aria-label={`Knowledge graph with ${counts.nodes} entities and ${counts.edges} relations`}
        data-testid="graph-canvas"
        data-nodes={counts.nodes}
        data-edges={counts.edges}
        data-lit={counts.lit}
        className="mt-2 min-h-0 flex-1 overflow-hidden rounded-card border border-line bg-canvas"
      />
    </div>
  );
}
