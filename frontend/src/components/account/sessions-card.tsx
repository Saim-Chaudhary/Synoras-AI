"use client";

import { useState } from "react";

import { buttonClass } from "@/components/button";
import ConfirmBox from "@/components/confirm-box";
import { logoutEverywhere } from "@/lib/account";
import { leaveToLogin } from "@/lib/session";

import { problemText } from "./problem";
import Section from "./section";

export default function SessionsCard() {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await logoutEverywhere();
      leaveToLogin("You were signed out of all your devices.");
    } catch (problem) {
      setError(problemText(problem));
      setBusy(false);
    }
  }

  return (
    <Section
      id="sessions-title"
      title="Sessions"
      description="Signed in on a phone or a computer you no longer use? End every session."
    >
      {asking ? (
        <ConfirmBox
          title="Log out of all devices?"
          detail="You will be signed out here too, and need to log in again everywhere."
          confirmLabel="Log out everywhere"
          busyLabel="Logging out..."
          safe
          busy={busy}
          error={error}
          onConfirm={() => void confirm()}
          onCancel={() => setAsking(false)}
        />
      ) : (
        <button type="button" onClick={() => setAsking(true)} className={buttonClass("secondary")}>
          Log out of all devices
        </button>
      )}
    </Section>
  );
}
