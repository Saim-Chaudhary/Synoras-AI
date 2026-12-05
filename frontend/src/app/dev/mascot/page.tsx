// A development-only page that shows every state of the mascot: /dev/mascot.
// In a production build it answers 404.

import { notFound } from "next/navigation";

import Mascot, { type MascotState, type MascotTier } from "@/components/mascot/mascot";

const POSES: { name: string; state: MascotState; tier?: MascotTier }[] = [
  { name: "Idle", state: "idle" },
  { name: "Thinking", state: "thinking" },
  { name: "Routing: Local", state: "routing", tier: "local" },
  { name: "Routing: Small cloud", state: "routing", tier: "small_cloud" },
  { name: "Routing: Strong cloud", state: "routing", tier: "strong_cloud" },
  { name: "Saved", state: "saved" },
  { name: "Conflict", state: "conflict" },
  { name: "Error", state: "error" },
];

export default function MascotGallery() {
  if (process.env.NODE_ENV === "production") notFound();

  return (
    <main className="min-h-dvh bg-canvas p-8">
      <h1 className="text-2xl font-semibold text-ink">Mascot gallery (development only)</h1>
      <p className="mt-1 text-ink-muted">Point at a figure to see its state. Click it for a tip.</p>
      <ul className="mt-16 grid grid-cols-2 gap-x-4 gap-y-12 md:grid-cols-4">
        {POSES.map((pose) => (
          <li key={pose.name} className="flex flex-col items-center gap-8">
            <Mascot state={pose.state} tier={pose.tier} size={150} interactive />
            <p className="text-sm font-medium text-ink">{pose.name}</p>
          </li>
        ))}
      </ul>
      <p className="mt-12 flex items-end justify-center gap-6 text-sm text-ink-muted">
        Small size, as used in the chat:
        <Mascot state="routing" tier="small_cloud" size={48} />
        <Mascot state="error" size={48} />
      </p>
    </main>
  );
}
