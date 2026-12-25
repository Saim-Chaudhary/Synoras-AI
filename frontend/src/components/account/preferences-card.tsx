"use client";

import { useMascotAnimations, useShowMascot } from "@/components/mascot/use-show-mascot";
import Switch from "@/components/switch";

import Section from "./section";

// Settings that belong to this device. (Theme stays on the sun and moon button at the top.)
export default function PreferencesCard() {
  const [showMascot, setShowMascot] = useShowMascot();
  const [animations, setAnimations] = useMascotAnimations();
  return (
    <Section id="prefs-title" title="Preferences" description="Kept in this browser only.">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p id="mascot-switch-label" className="text-sm font-medium text-ink">
            Show the Synoras mascot
          </p>
          <p className="text-sm text-ink-muted">The little robot in chats and empty screens.</p>
        </div>
        <Switch checked={showMascot} onChange={setShowMascot} labelledBy="mascot-switch-label" />
      </div>
      <div className="mt-3 flex items-center justify-between gap-4">
        <div>
          <p id="mascot-motion-label" className="text-sm font-medium text-ink">
            Mascot animations
          </p>
          <p className="text-sm text-ink-muted">Blinking, sleeping, waving and reactions. Off keeps it still.</p>
        </div>
        <Switch checked={animations} onChange={setAnimations} labelledBy="mascot-motion-label" />
      </div>
    </Section>
  );
}
