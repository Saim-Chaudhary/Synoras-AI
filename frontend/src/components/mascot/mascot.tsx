"use client";

// "Pebble", the Synoras mascot. Give it a state (and a tier while routing); it draws the pose.
// With `interactive` it also looks after the pointer, shows its state on hover, and hops and
// gives a tip when clicked (or Enter / Space). The tips are a fixed list: no network calls.

import { useEffect, useRef, useState } from "react";

import { tierLabel } from "@/lib/format";

import MascotArt, { type MascotState, type MascotTier } from "./mascot-art";

export type { MascotState, MascotTier };

const TIPS = [
  "Press Enter to send, Shift+Enter for a new line.",
  "Use Projects to keep the chats, tasks and notes of one piece of work together.",
  "Stop keeps the part of the reply that was already written.",
  "You can edit your last message and send it again.",
  "The line under a reply shows which model answered and the estimated cost.",
  "Search in the sidebar looks at titles and message text.",
  "Ask for an example if an explanation is not clear.",
  "Say who the answer is for, and you get a better answer.",
];

export function mascotLabel(state: MascotState, tier?: MascotTier): string {
  if (state === "routing") return `Routing to ${tierLabel(tier ?? "local")}`;
  return {
    idle: "Idle",
    thinking: "Thinking",
    saved: "Saved",
    conflict: "Memory conflict",
    error: "Something went wrong",
  }[state];
}

// While idle, the eyes turn a little towards the pointer.
function useEyesFollowPointer(active: boolean) {
  const eyes = useRef<SVGGElement>(null);
  useEffect(() => {
    const group = eyes.current;
    if (!active || !group || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    let pointer = { x: 0, y: 0 };
    const move = () => {
      frame = 0;
      const box = group.ownerSVGElement?.getBoundingClientRect();
      if (!box) return;
      const dx = pointer.x - (box.left + box.width / 2);
      const dy = pointer.y - (box.top + box.height / 2);
      const distance = Math.hypot(dx, dy) || 1;
      const reach = Math.min(distance / 30, 7); // at most 7 units of the 300-wide drawing
      group.style.transform = `translate(${(dx / distance) * reach}px, ${(dy / distance) * reach}px)`;
    };
    // At most one update per screen frame, however fast the pointer moves.
    const onMove = (event: PointerEvent) => {
      pointer = { x: event.clientX, y: event.clientY };
      if (!frame) frame = requestAnimationFrame(move);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(frame);
      group.style.transform = "";
    };
  }, [active]);
  return eyes;
}

type Props = {
  state?: MascotState;
  tier?: MascotTier;
  size?: number;
  interactive?: boolean;
  announce?: boolean; // read the state aloud to screen readers when it changes
  className?: string;
  tipAlign?: "center" | "left"; // "left" when the mascot sits at the left edge of a column
};

export default function Mascot({
  state = "idle",
  tier,
  size = 160,
  interactive = false,
  announce = true,
  className = "",
  tipAlign = "center",
}: Props) {
  const eyes = useEyesFollowPointer(interactive && state === "idle");
  const [tip, setTip] = useState<string | null>(null);
  const [hop, setHop] = useState(false);
  const nextTip = useRef(0);
  const label = mascotLabel(state, tier);

  useEffect(() => {
    if (tip === null) return;
    const timer = setTimeout(() => setTip(null), 6000);
    return () => clearTimeout(timer);
  }, [tip]);

  useEffect(() => {
    if (!hop) return;
    const timer = setTimeout(() => setHop(false), 700);
    return () => clearTimeout(timer);
  }, [hop]);

  function poke() {
    setHop(true);
    setTip(TIPS[nextTip.current % TIPS.length]);
    nextTip.current += 1;
  }

  const art = <MascotArt state={state} tier={tier} hop={hop} lookRef={eyes} />;
  const status = announce && (
    <span className="sr-only" role="status">
      {label}
    </span>
  );

  if (!interactive) {
    return (
      <span className={`inline-block shrink-0 ${className}`} style={{ width: size, height: size }} data-mascot={state}>
        {art}
        {status}
      </span>
    );
  }

  return (
    <span
      className={`group relative inline-block shrink-0 ${className}`}
      data-mascot={state}
      onKeyDown={(event) => event.key === "Escape" && setTip(null)}
    >
      {tip && (
        <span
          role="status"
          className={`absolute bottom-full z-30 mb-1 w-56 rounded-card border border-line-strong bg-raised px-3 py-2 text-center text-sm text-ink shadow-soft ${
            tipAlign === "left" ? "left-0" : "left-1/2 -translate-x-1/2"
          }`}
        >
          {tip}
        </span>
      )}
      <button
        type="button"
        onClick={poke}
        aria-label={`Pebble, the helper. ${label}. Press for a tip.`}
        className="block rounded-card"
        style={{ width: size, height: size }}
      >
        {art}
      </button>
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute top-full z-20 whitespace-nowrap rounded-full border border-line bg-raised px-2 py-0.5 text-xs text-ink-muted opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 ${
          tipAlign === "left" ? "left-0" : "left-1/2 -translate-x-1/2"
        }`}
      >
        {label}
      </span>
      {status}
    </span>
  );
}
