"use client";

// "Pebble", the Synoras mascot. Give it a state (and a tier while routing); it draws the pose.
// With `interactive` it also looks after the pointer, shows its state on hover, and hops and
// gives a tip when clicked (or Enter / Space). The tips are a fixed list: no network calls.

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { tierLabel } from "@/lib/format";
import { pokeMascot, readLife, RESTING, subscribeLife, type Life, type Poke } from "@/lib/mascot-life";

import MascotArt, { type MascotFace, type MascotState, type MascotTier } from "./mascot-art";
import { useMascotAnimations } from "./use-show-mascot";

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
  primary?: boolean; // has a life of its own: blinks, sleeps, waves and reacts (A106)
  avatar?: boolean; // the small one beside a message: only thinking and one happy blink
  cheer?: boolean; // the avatar's happy blink when its answer is finished
  bubbleAt?: "left" | "right" | "top";
};

const BUBBLE = { error: "?", celebrate: "\u2726", happy: "\u2665", wave: "!" } as const;
const POKE_BUBBLE: Record<Poke, string | null> = { love: "\u2665", giggle: "\u2726", wink: null, surprised: "!", spin: "\u2726", dizzy: "?" };
const FACE = { error: "confused", celebrate: "celebrate", happy: "happy", wave: "wave" } as const;
const never = () => () => {};
const resting = () => RESTING;

// The shared life of the primary mascots. Not subscribed (and so no timers) when switched off.
function useLife(on: boolean): Life {
  return useSyncExternalStore(on ? subscribeLife : never, on ? readLife : resting, resting);
}

export default function Mascot({
  state = "idle",
  tier,
  size = 160,
  interactive = false,
  announce = true,
  className = "",
  tipAlign = "center",
  primary = false,
  avatar = false,
  cheer = false,
  bubbleAt = "right",
}: Props) {
  const [animations] = useMascotAnimations();
  const life = useLife(primary && animations);
  // Thinking, saved and the other states come first: life only shows while idle. An error
  // reaction may also show on top of the error state.
  const idle = state === "idle";
  const emote = life.emote && (idle || life.emote === "error") ? life.emote : null;
  const sleeping = idle && !emote && life.sleep !== "awake" ? life.sleep : null;
  // ("confused" also tilts the head of the error state.)
  let face: MascotFace | undefined = emote ? (emote === "poke" ? life.poke : FACE[emote]) : (sleeping ?? undefined);
  if (avatar && cheer && animations) face = "happy";
  const bubble = emote ? (emote === "poke" ? POKE_BUBBLE[life.poke] : BUBBLE[emote]) : sleeping === "asleep" ? "z" : null;
  const clickable = primary && animations;
  const eyes = useEyesFollowPointer(animations && interactive && idle && !sleeping);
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
    if (clickable) pokeMascot();
    setHop(!clickable); // a primary mascot has its own reactions instead of the plain hop
    setTip(TIPS[nextTip.current % TIPS.length]);
    nextTip.current += 1;
  }

  const art = (
    <MascotArt
      state={state}
      tier={tier}
      hop={hop}
      lookRef={eyes}
      face={face}
      kind={primary ? "primary" : avatar ? "avatar" : undefined}
      blink={idle && !face && life.blink}
      look={idle && !face ? life.look : 0}
      wiggle={idle && !face && life.wiggle}
      calm={!animations}
    />
  );
  // decoration only: a screen reader never hears it
  const emoteBubble = bubble && (
    <span aria-hidden="true" className={`mascot-bubble mascot-bubble-${bubbleAt}`} data-testid="mascot-bubble">
      {bubble}
    </span>
  );
  const status = announce && (
    <span className="sr-only" role="status">
      {label}
    </span>
  );

  if (!interactive) {
    // A mouse or finger can play with it. It is decoration: not a button, and it takes no focus.
    return (
      <span
        className={`relative inline-block shrink-0 ${clickable ? "cursor-pointer select-none" : ""} ${className}`}
        style={{ width: size, height: size }}
        data-mascot={state}
        onClick={clickable ? pokeMascot : undefined}
      >
        {art}
        {emoteBubble}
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
      {emoteBubble}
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
