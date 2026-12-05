import { NoMemoriesArt } from "@/components/illustrations/empty-states";

// The page /memory: a placeholder until the Memory step is built (see docs/progress.md).
export default function MemoryPage() {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-4 py-16 text-center">
      <NoMemoriesArt className="h-28 w-auto" />
      <h1 className="mt-4 text-2xl font-semibold tracking-tight text-ink">Memory</h1>
      <p className="mt-1 font-medium text-ink-muted">Coming soon</p>
      <p className="mt-2 text-ink-muted">
        Here you will see what Synoras remembers about you, how sure it is, and be able to correct or delete it.
      </p>
    </div>
  );
}
