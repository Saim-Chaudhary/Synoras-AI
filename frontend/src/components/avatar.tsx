// A round badge with the person's initials (no pictures are uploaded or fetched).
// "Ali Khan" -> "AK", "Ali" -> "A". Colors come from the theme.

export function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  const first = Array.from(words[0])[0] ?? "?";
  const last = words.length > 1 ? (Array.from(words[words.length - 1])[0] ?? "") : "";
  return (first + last).toUpperCase();
}

export default function Avatar({ name, size = "sm" }: { name: string; size?: "sm" | "lg" | "xl" }) {
  return (
    <span
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center rounded-full bg-highlight-soft font-semibold text-accent ${
        size === "xl" ? "size-20 text-3xl" : size === "lg" ? "size-16 text-2xl" : "size-8 text-sm"
      }`}
    >
      {initialsOf(name)}
    </span>
  );
}
