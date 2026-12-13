// The small shape of an entity type, in its color. Decoration: the type's name is always beside it.

import { TYPE_SHAPES, typeToken } from "./graph-types";

export default function TypeMark({ type }: { type: string }) {
  const known = type in TYPE_SHAPES ? (type as keyof typeof TYPE_SHAPES) : "Other";
  return (
    <svg viewBox="0 0 16 16" className="size-3.5 shrink-0" style={{ fill: `var(${typeToken(known)})` }} aria-hidden="true">
      <path d={TYPE_SHAPES[known].path} />
    </svg>
  );
}
