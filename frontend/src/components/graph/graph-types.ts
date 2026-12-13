// The entity types the extraction uses (backend/app/rag/extraction_llm.py), their color tokens
// and their shapes. Each type has its own shape too, so colour is never the only difference.

export const TYPES = ["Person", "Organization", "Concept", "Method", "Technology", "Place", "Event", "Other"] as const;

export function typeToken(type: string): string {
  return `--graph-${type.toLowerCase()}`;
}

// canvas: the shape name Cytoscape draws. path: the same shape for the legend (a 16 x 16 box).
export const TYPE_SHAPES = {
  Person: { canvas: "ellipse", path: "M8 2a6 6 0 1 1 0 12a6 6 0 1 1 0-12z" },
  Organization: { canvas: "round-rectangle", path: "M4 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z" },
  Concept: { canvas: "diamond", path: "M8 1l7 7-7 7-7-7z" },
  Method: { canvas: "triangle", path: "M8 1.5L15 14H1z" },
  Technology: { canvas: "hexagon", path: "M4.5 2h7L15 8l-3.5 6h-7L1 8z" },
  Place: { canvas: "pentagon", path: "M8 1l7 5.2-2.7 8.3H3.7L1 6.2z" },
  Event: { canvas: "star", path: "M8 .8l2 4.8 5.2.4-4 3.4 1.3 5.1L8 11.7l-4.5 2.8 1.3-5.1-4-3.4 5.2-.4z" },
  Other: { canvas: "octagon", path: "M5 1h6l4 4v6l-4 4H5l-4-4V5z" },
  Document: { canvas: "rectangle", path: "M3 1h10v14H3z" },
} as const;
