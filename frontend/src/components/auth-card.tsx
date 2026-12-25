import Link from "next/link";
import type { ReactNode } from "react";

import { AnimatedLogo } from "@/components/animated-mark";
import ThemeToggle from "@/components/app-shell/theme-toggle";
import { EyeIcon, MemoryIcon, RouteIcon } from "@/components/icons";
import Companion from "@/components/mascot/companion";
import MemoryScene from "@/components/illustrations/memory-scene";
import RoutingScene from "@/components/illustrations/routing-scene";
import { Entrance } from "@/components/motion/safe-motion";
import { BackgroundBeams } from "@/components/ui/background-beams";

// The login and register pages (decisions A26, A28, A29).
// From 1024 px wide: a dark brand panel on the left (logo, one promise, three benefits and a large
// picture), the form on the right. On a phone: a compact header (logo, promise, a small copy of the
// picture), then the form. The form column has one loud element (the main button) and one quiet way
// to the other page: a plain line under the form ("New to Synoras? Create an account").
// The picture says one thing each: login shows how memory works, register shows how a model is chosen.
type Props = {
  title: string;
  subtitle: string;
  switchPrompt: string; // "New to Synoras?"
  switchLabel: string; // "Create an account"
  switchHref: "/login" | "/register";
  art: "memory" | "routing";
  children: ReactNode;
};

// The panel says one thing, the same thing as its picture: login = memory, register = routing.
const COPY = {
  memory: {
    headline: "An AI that remembers, and tells you what it remembered.",
    detail: "Documents become a graph. Memories fade and get checked. Conflicts wait for your choice.",
  },
  routing: {
    headline: "The right model for every task.",
    detail: "Easy work stays local and cheap. Hard work goes to the strongest model. Every choice is logged.",
  },
} as const;

const BENEFITS = [
  { icon: MemoryIcon, text: "Memory that stays accurate" },
  { icon: RouteIcon, text: "The right model for each task" },
  { icon: EyeIcon, text: "See what the AI used" },
];

export default function AuthCard({ title, subtitle, switchPrompt, switchLabel, switchHref, art, children }: Props) {
  const Scene = art === "memory" ? MemoryScene : RoutingScene;
  const { headline, detail } = COPY[art];

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[6fr_5fr]">
      {/* phone and tablet: compact header */}
      <header className="flex items-center justify-between gap-4 bg-panel px-5 py-4 text-on-panel lg:hidden">
        <div className="min-w-0">
          <AnimatedLogo size={30} mode="ambient" tone="onDark" />
          <p className="mt-3 max-w-[16rem] text-sm leading-5 text-on-panel/90">{headline}</p>
        </div>
        <Scene compact className="h-40 w-auto shrink-0" />
      </header>

      {/* desktop: the brand panel */}
      <aside className="relative hidden min-h-dvh overflow-hidden bg-panel px-10 py-6 text-on-panel lg:flex">
        <BackgroundBeams />
        <div className="relative mx-auto flex w-full max-w-[42rem] flex-col 2xl:max-w-[50rem]">
          <Entrance>
            <AnimatedLogo size={32} mode="ambient" tone="onDark" />
            <h2 className="mt-4 text-xl font-bold leading-7">{headline}</h2>
            {detail && <p className="mt-1 text-[13px] leading-5 text-on-panel/90">{detail}</p>}
            <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5">
              {BENEFITS.map(({ icon: BenefitIcon, text }) => (
                <li key={text} className="flex items-center gap-2 text-[13px] text-on-panel/90">
                  <span className="flex size-6 items-center justify-center rounded-full border border-on-panel/30 text-panel-teal">
                    <BenefitIcon className="size-3.5" />
                  </span>
                  {text}
                </li>
              ))}
            </ul>
          </Entrance>
          <div className="relative mt-3 min-h-0 flex-1">
            <Scene className="absolute inset-0 h-full w-full" />
          </div>
        </div>
      </aside>

      <main className="relative flex min-h-[calc(100dvh-6.5rem)] flex-col items-center justify-center px-5 py-10 sm:px-8 lg:min-h-dvh">
        <div className="absolute right-2 top-2 sm:right-4 sm:top-4">
          <ThemeToggle />
        </div>

        <Entrance className="w-full max-w-[24rem]">
          {/* a fixed box: nothing moves when the mascot is switched off */}
          <div className="mb-3 h-16">
            <Companion size={64} />
          </div>

          <div>
            <h1 className="text-[32px] font-bold leading-[38px] text-ink">{title}</h1>
            <p className="mt-2 text-base text-ink-muted">{subtitle}</p>
          </div>

          <div className="mt-8">{children}</div>

          <div>
            <p className="mt-8 text-center text-[15px] text-ink-muted">
              {switchPrompt}{" "}
              <Link
                href={switchHref}
                className="inline-flex min-h-10 items-center font-medium text-accent underline underline-offset-4 hover:text-accent-hover"
              >
                {switchLabel}
              </Link>
            </p>
            <p className="mt-2 text-center text-xs text-ink-faint">Your chats stay private to your account.</p>
          </div>
        </Entrance>
      </main>
    </div>
  );
}
