// The entity types the extraction uses (backend/app/rag/extraction_llm.py) and their color tokens.

export const TYPES = ["Person", "Organization", "Concept", "Method", "Technology", "Place", "Event", "Other"] as const;

export function typeToken(type: string): string {
  return `--graph-${type.toLowerCase()}`;
}

// Tailwind class names must be written out in full so the build can find them.
export const TYPE_DOT: Record<string, string> = {
  Person: "bg-graph-person",
  Organization: "bg-graph-organization",
  Concept: "bg-graph-concept",
  Method: "bg-graph-method",
  Technology: "bg-graph-technology",
  Place: "bg-graph-place",
  Event: "bg-graph-event",
  Other: "bg-graph-other",
};
