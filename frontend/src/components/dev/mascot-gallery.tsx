"use client";

// Every state of the mascot, moving. "Reduced motion" shows the still poses that a person who
// asked their computer for less motion would get.

import { useState } from "react";

import { buttonClass } from "@/components/button";
import Companion from "@/components/mascot/companion";
import Mascot, { type MascotState, type MascotTier } from "@/components/mascot/mascot";
import MascotArt, { type MascotFace } from "@/components/mascot/mascot-art";
import { emitMascotEvent, type MascotEvent } from "@/lib/mascot-life";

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

// The looks Pebble puts on by itself (decisions A106), each held still so they can be compared.
const LOOKS: { name: string; face?: MascotFace; blink?: boolean; look?: -1 | 1; bubble?: string }[] = [
  { name: "Awake" },
  { name: "Blink", blink: true },
  { name: "Looks left", look: -1 },
  { name: "Looks right", look: 1 },
  { name: "Drowsy (60 s)", face: "drowsy" },
  { name: "Asleep (3 min)", face: "asleep", bubble: "z" },
  { name: "Wave", face: "wave", bubble: "!" },
  { name: "Happy", face: "happy", bubble: "\u2665" },
  { name: "Celebrate", face: "celebrate", bubble: "\u2726" },
  { name: "Confused", face: "confused", bubble: "?" },
  { name: "Click: hearts", face: "love", bubble: "\u2665" },
  { name: "Click: giggle", face: "giggle", bubble: "\u2726" },
  { name: "Click: wink", face: "wink" },
  { name: "Click: surprise", face: "surprised", bubble: "!" },
  { name: "Click: spin", face: "spin", bubble: "\u2726" },
  { name: "Five quick clicks", face: "dizzy", bubble: "?" },
];

const EVENTS: MascotEvent[] = ["answer_done", "send_failed", "step_retry", "document_indexed", "project_created", "all_tasks_done"];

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
      <h3 className="mt-12 text-lg font-semibold text-ink">Expressions</h3>
      <ul className="mt-6 grid grid-cols-2 gap-x-4 gap-y-8 md:grid-cols-5" data-testid="mascot-looks">
        {LOOKS.map((item) => (
          <li key={item.name} className="flex flex-col items-center gap-3">
            <span key={run} className="relative inline-block" style={{ width: 96, height: 96 }}>
              <MascotArt state="idle" hop={false} kind="primary" face={item.face} blink={item.blink} look={item.look} />
              {item.bubble && (
                <span aria-hidden="true" className="mascot-bubble mascot-bubble-right">
                  {item.bubble}
                </span>
              )}
            </span>
            <p className="text-sm font-medium text-ink">{item.name}</p>
          </li>
        ))}
      </ul>

      <h3 className="mt-12 text-lg font-semibold text-ink">Live: blinks, sleeps and reacts (click it)</h3>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {EVENTS.map((event) => (
          <button key={event} type="button" className={buttonClass("secondary")} onClick={() => emitMascotEvent(event)}>
            {event}
          </button>
        ))}
      </div>
      <div className="mt-10 flex justify-center pb-6">
        <Companion size={120} />
      </div>
    </div>
  );
}
