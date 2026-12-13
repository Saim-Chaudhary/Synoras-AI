"use client";

// Every state of the mascot, moving. "Reduced motion" shows the still poses that a person who
// asked their computer for less motion would get.

import { useState } from "react";

import { buttonClass } from "@/components/button";
import Mascot, { type MascotState, type MascotTier } from "@/components/mascot/mascot";

const STATES: { name: string; state: MascotState; tier?: MascotTier }[] = [
  { name: "Idle", state: "idle" },
  { name: "Thinking", state: "thinking" },
  { name: "Routing: local", state: "routing", tier: "local" },
  { name: "Routing: small cloud", state: "routing", tier: "small_cloud" },
  { name: "Routing: strong cloud", state: "routing", tier: "strong_cloud" },
  { name: "Saved", state: "saved" },
  { name: "Conflict", state: "conflict" },
  { name: "Error", state: "error" },
];

export default function MascotGallery() {
  const [still, setStill] = useState(false);
  // A new number remounts the figure, so a one-time animation plays again.
  const [run, setRun] = useState(0);
  const [gesture, setGesture] = useState<"wave" | "glance">("wave");
  const play = (next: "wave" | "glance") => {
    setGesture(next);
    setRun((n) => n + 1);
  };

  return (
    <div data-still={still}>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={buttonClass("secondary")} onClick={() => play("wave")}>
          Greeting wave
        </button>
        <button type="button" className={buttonClass("secondary")} onClick={() => play("glance")}>
          Glance (a reply starts)
        </button>
        <button type="button" className={buttonClass("secondary")} onClick={() => setRun((n) => n + 1)}>
          Replay saved and error
        </button>
        <label className="inline-flex min-h-10 items-center gap-2 px-2 text-sm text-ink">
          <input type="checkbox" checked={still} onChange={(event) => setStill(event.target.checked)} className="size-4" />
          Reduced motion
        </label>
      </div>
      <ul className="mt-12 grid grid-cols-2 gap-x-4 gap-y-12 md:grid-cols-4">
        {STATES.map((pose) => (
          <li key={pose.name} className="flex flex-col items-center gap-8">
            <div key={run} data-gesture={pose.state === "idle" ? gesture : undefined}>
              <Mascot state={pose.state} tier={pose.tier} size={120} interactive announce={false} />
            </div>
            <p className="text-sm font-medium text-ink">{pose.name}</p>
          </li>
        ))}
      </ul>
      <p className="mt-10 flex items-end justify-center gap-6 text-sm text-ink-muted">
        At chat size:
        {(["idle", "thinking", "saved", "error"] as const).map((state) => (
          <Mascot key={state} state={state} size={40} announce={false} />
        ))}
      </p>
    </div>
  );
}
