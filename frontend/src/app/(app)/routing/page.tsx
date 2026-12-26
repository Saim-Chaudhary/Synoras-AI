import { Suspense } from "react";

import RoutingPage from "@/components/routing/routing-page";

// /routing reads ?chat= or ?project= from the address, so it needs a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<p role="status" className="px-4 py-12 text-center text-ink-muted">Loading the log...</p>}>
      <RoutingPage />
    </Suspense>
  );
}
