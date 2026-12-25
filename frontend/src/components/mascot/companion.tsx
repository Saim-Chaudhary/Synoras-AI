"use client";

// The small Pebble that is always on screen (sidebar, top bar on phones, login pages). It is
// decoration only: hidden from screen readers and never focused. It also says hello once.

import { useEffect } from "react";

import { emitMascotEvent } from "@/lib/mascot-life";

import Mascot, { type MascotState, type MascotTier } from "./mascot";
import { useShowMascot } from "./use-show-mascot";

type Props = {
  size?: number;
  state?: MascotState;
  tier?: MascotTier;
  bubbleAt?: "left" | "right" | "top";
  className?: string;
};

export default function Companion({ size = 40, state = "idle", tier, bubbleAt, className = "" }: Props) {
  const [show] = useShowMascot();

  useEffect(() => {
    emitMascotEvent("app_start"); // greets at most once per session
  }, []);

  if (!show) return null;
  return (
    <span aria-hidden="true" className={`inline-flex shrink-0 ${className}`} data-testid="companion">
      <Mascot primary announce={false} size={size} state={state} tier={tier} bubbleAt={bubbleAt} />
    </span>
  );
}
