"use client";

// The Progress tab of a project: the project state, the inbox of suggested updates, and what was
// accepted (decisions A77). Only for this project: nothing here is shared with other projects or chats.

import { useCallback, useState } from "react";

import FactsLists from "@/components/projects/progress/facts-lists";
import StateCard from "@/components/projects/progress/state-card";
import SuggestionsInbox from "@/components/projects/progress/suggestions-inbox";
import TrackingSwitch from "@/components/projects/progress/tracking-switch";
import { useProject } from "@/components/projects/project-context";

export default function ProgressPage() {
  const { project, tracking, refreshTracking, refreshProject } = useProject();
  const projectId = project.project_id;
  // Goes up after every change, so the three parts read their data again.
  const [version, setVersion] = useState(0);

  const changed = useCallback(() => {
    setVersion((n) => n + 1);
    void refreshTracking();
    void refreshProject(); // an accepted task change moves the progress bar
  }, [refreshTracking, refreshProject]);

  if (!tracking) {
    return (
      <p role="status" className="text-ink-muted">
        Loading...
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <div className="tracking-card">
        <TrackingSwitch projectId={projectId} tracking={tracking} onChanged={changed} />
      </div>
      <StateCard projectId={projectId} version={version} enabled={tracking.enabled} />
      {tracking.enabled && <SuggestionsInbox projectId={projectId} version={version} onChanged={changed} />}
      <FactsLists projectId={projectId} version={version} onChanged={changed} />
    </div>
  );
}
