"use client";

import { useState } from "react";

import { useShell } from "@/components/app-shell/shell-context";
import { BulbIcon, CalendarIcon, CodeIcon } from "@/components/icons";
import { EmptyChatArt } from "@/components/illustrations/empty-states";
import Mascot from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";

function greetingFor(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

// Ideas to start with. Picking one only fills the message box; the person still presses Send.
const STARTERS = [
  { text: "Explain something in simple words", icon: BulbIcon },
  { text: "Help me plan my week", icon: CalendarIcon },
  { text: "Write a short code example and explain it", icon: CodeIcon },
];

// The top of an empty chat: the mascot (it waves once) and a greeting with the user's first name.
export default function EmptyChat() {
  const { user } = useShell();
  const [greeting] = useState(() => greetingFor(new Date().getHours()));
  const [showMascot] = useShowMascot();
  const firstName = user.name.trim().split(/\s+/)[0];

  return (
    <div className="flex flex-col items-center px-2 pb-6 text-center">
      {/* one after another, from the top: mascot, greeting, question, then the ideas below */}
      {showMascot ? (
        <div className="pop-in" data-gesture="wave">
          <Mascot size={96} interactive />
        </div>
      ) : (
        <EmptyChatArt className="pop-in h-24 w-auto" />
      )}
      <h1 className="rise-in mt-7 text-[clamp(24px,3.2vw,32px)] font-bold leading-tight text-ink [animation-delay:80ms]">
        {greeting}, {firstName}
      </h1>
      <p className="rise-in mt-1 text-[15.5px] text-ink-muted [animation-delay:150ms]">How can I help you today?</p>
    </div>
  );
}

// The three ideas under the message box.
export function Starters({ onPick }: { onPick: (text: string) => void }) {
  return (
    <ul className="mt-3 grid gap-2.5 sm:grid-cols-3">
      {STARTERS.map(({ text, icon: Icon }, index) => (
        <li key={text} className="rise-in" style={{ animationDelay: `${220 + index * 70}ms` }}>
          <button
            type="button"
            onClick={() => onPick(text)}
            className="flex h-full min-h-10 w-full items-start gap-2.5 rounded-card border border-line px-3 py-2.5 text-left text-sm font-medium leading-snug text-ink hover:border-accent hover:bg-sidebar"
          >
            <Icon className="size-4 shrink-0 text-accent" />
            {text}
          </button>
        </li>
      ))}
    </ul>
  );
}
