// What Pebble does by itself, and the little helper that features use to tell it what happened
// (decisions A106). Features only call emitMascotEvent("answer_done"); they know nothing about
// the drawing.
//
// There is ONE store for the whole app, so there is never more than one emote at a time and only
// one set of timers. Timers exist only while a primary mascot is on screen, and stop while the
// tab is hidden. Nothing here moves anything: the drawing reads this and CSS does the rest.

export type MascotEvent =
  | "app_start"
  | "signed_in"
  | "answer_done"
  | "send_failed"
  | "step_retry"
  | "task_failed"
  | "document_indexed"
  | "project_created"
  | "all_tasks_done";

export type Emote = "error" | "celebrate" | "happy" | "poke" | "wave";
// What a click makes it do, one after the other; five quick clicks make it dizzy.
export type Poke = "love" | "giggle" | "wink" | "surprised" | "spin" | "dizzy";

export type Life = {
  emote: Emote | null;
  sleep: "awake" | "drowsy" | "asleep";
  blink: boolean;
  look: -1 | 0 | 1;
  wiggle: boolean;
  poke: Poke; // which reaction, while emote is "poke"
};

const EMOTE_FOR: Record<MascotEvent, Emote> = {
  app_start: "wave",
  signed_in: "wave",
  answer_done: "happy",
  send_failed: "error",
  step_retry: "error",
  task_failed: "error",
  document_indexed: "celebrate",
  project_created: "celebrate",
  all_tasks_done: "celebrate",
};
// error first, then celebrate, happy, a click, wave; idle is what is left
const PRIORITY: Record<Emote, number> = { error: 4, celebrate: 3, happy: 2, poke: 1.5, wave: 1 };
const DURATION: Record<Emote, number> = { error: 3000, celebrate: 2000, happy: 1600, poke: 1400, wave: 2200 };
const POKES: Poke[] = ["love", "giggle", "wink", "surprised", "spin"];
const QUICK_CLICKS = 5; // this many within QUICK_MS
const QUICK_MS = 3000;

const DROWSY_AFTER = 60_000;
const ASLEEP_AFTER = 180_000;
const WAVED_KEY = "synoras_waved"; // in sessionStorage: one greeting per session

export const RESTING: Life = { emote: null, sleep: "awake", blink: false, look: 0, wiggle: false, poke: "love" };

let life: Life = RESTING;
let emoteUntil = 0;
let lastActivity = 0;
const listeners = new Set<() => void>();
const timers = new Map<string, ReturnType<typeof setTimeout>>();

function set(change: Partial<Life>): void {
  life = { ...life, ...change };
  listeners.forEach((listener) => listener());
}

function later(name: string, ms: number, job: () => void): void {
  clearTimeout(timers.get(name));
  timers.set(name, setTimeout(job, ms));
}

function stopTimers(): void {
  timers.forEach((timer) => clearTimeout(timer));
  timers.clear();
}

const between = (low: number, high: number) => low + Math.random() * (high - low);
const stillWanted = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// The small movements of an awake, idle mascot. None of them with "reduced motion".
function move(): void {
  if (stillWanted() || life.sleep === "asleep") return;
  later("blink", between(3000, 6000), () => {
    set({ blink: true });
    later("unblink", 160, () => {
      set({ blink: false });
      move();
    });
  });
  if (!timers.has("look")) {
    later("look", between(7000, 13000), () => {
      set({ look: Math.random() < 0.5 ? -1 : 1 });
      later("unlook", 1300, () => {
        set({ look: 0 });
        timers.delete("look");
        move();
      });
    });
  }
  if (!timers.has("wiggle")) {
    later("wiggle", between(10000, 19000), () => {
      set({ wiggle: true });
      later("unwiggle", 700, () => {
        set({ wiggle: false });
        timers.delete("wiggle");
        move();
      });
    });
  }
}

function sleepLater(): void {
  const idleFor = Date.now() - lastActivity;
  later("drowsy", Math.max(DROWSY_AFTER - idleFor, 0), () => set({ sleep: "drowsy" }));
  later("asleep", Math.max(ASLEEP_AFTER - idleFor, 0), () => {
    ["blink", "unblink", "look", "unlook", "wiggle", "unwiggle"].forEach((name) => {
      clearTimeout(timers.get(name));
      timers.delete(name);
    });
    set({ sleep: "asleep", blink: false, look: 0, wiggle: false });
  });
}

function endEmoteLater(): void {
  if (!life.emote) return;
  later("emote", Math.max(emoteUntil - Date.now(), 0), () => set({ emote: null }));
}

// Any pointer, key or scroll activity. A sleeping mascot wakes with a blink.
function active(): void {
  const now = Date.now();
  const wasAway = life.sleep !== "awake";
  if (!wasAway && now - lastActivity < 1000) return; // a moving pointer sends hundreds of events
  lastActivity = now;
  if (wasAway) {
    set({ sleep: "awake", blink: !stillWanted() });
    later("unblink", 220, () => {
      set({ blink: false });
      move();
    });
  }
  sleepLater();
}

function visibility(): void {
  if (document.hidden) {
    stopTimers();
    set({ blink: false, look: 0, wiggle: false });
  } else {
    lastActivity = 0;
    active();
    endEmoteLater();
    move();
  }
}

const ACTIVITY = ["pointermove", "pointerdown", "keydown", "scroll", "touchstart"] as const;

function start(): void {
  ACTIVITY.forEach((name) => window.addEventListener(name, active, { passive: true, capture: true }));
  document.addEventListener("visibilitychange", visibility);
  lastActivity = Date.now();
  life = { ...life, sleep: "awake" };
  if (life.emote && Date.now() >= emoteUntil) life = { ...life, emote: null };
  if (document.hidden) return;
  sleepLater();
  endEmoteLater();
  move();
}

function stop(): void {
  ACTIVITY.forEach((name) => window.removeEventListener(name, active, { capture: true }));
  document.removeEventListener("visibilitychange", visibility);
  stopTimers();
  life = { ...life, blink: false, look: 0, wiggle: false, sleep: "awake" };
}

export function subscribeLife(listener: () => void): () => void {
  listeners.add(listener);
  if (listeners.size === 1) start();
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) stop();
  };
}

export function readLife(): Life {
  return life;
}

export function emitMascotEvent(event: MascotEvent): void {
  if (typeof window === "undefined") return;
  if (event === "app_start" || event === "signed_in") {
    try {
      if (window.sessionStorage.getItem(WAVED_KEY)) return;
      window.sessionStorage.setItem(WAVED_KEY, "1");
    } catch {
      // storage blocked: greet anyway
    }
  }
  const emote = EMOTE_FOR[event];
  // a weaker emote never cuts a stronger one short
  if (life.emote && Date.now() < emoteUntil && PRIORITY[emote] < PRIORITY[life.emote]) return;
  emoteUntil = Date.now() + DURATION[emote];
  set({ emote, sleep: "awake" });
  if (listeners.size > 0 && !document.hidden) endEmoteLater();
}

let pokes = 0;
let recent: number[] = [];

// Someone clicked it. A sleeping mascot wakes; an error or a celebration is not interrupted.
export function pokeMascot(): void {
  if (life.emote && Date.now() < emoteUntil && PRIORITY[life.emote] > PRIORITY.poke) return;
  const now = Date.now();
  recent = [...recent.filter((at) => now - at < QUICK_MS), now];
  const dizzy = recent.length >= QUICK_CLICKS;
  const reaction: Poke = dizzy ? "dizzy" : POKES[pokes % POKES.length];
  if (dizzy) recent = [];
  else pokes += 1;
  emoteUntil = now + DURATION.poke;
  // back to "no emote" first, so the same reaction can play again
  set({ emote: null });
  set({ emote: "poke", poke: reaction, sleep: "awake" });
  endEmoteLater();
}
