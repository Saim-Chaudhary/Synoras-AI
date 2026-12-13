// A development-only page that shows every state of the mascot: /dev/mascot.
// In a production build it answers 404.

import { notFound } from "next/navigation";

import ThemeToggle from "@/components/app-shell/theme-toggle";
import MascotGallery from "@/components/dev/mascot-gallery";

export default function MascotPage() {
  if (process.env.NODE_ENV === "production") notFound();

  return (
    <main className="min-h-dvh bg-canvas p-6 sm:p-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink">Mascot gallery (development only)</h1>
          <p className="mt-1 text-ink-muted">Point at a figure to see its state. Click it for a tip.</p>
        </div>
        <ThemeToggle />
      </div>
      <div className="mt-6">
        <MascotGallery />
      </div>
    </main>
  );
}
