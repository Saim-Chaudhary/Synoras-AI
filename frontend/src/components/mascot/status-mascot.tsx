"use client";

// The mascot on the 404 and error pages. With "Show mascot" off, the old picture is shown.

import type { ReactNode } from "react";

import Mascot from "./mascot";
import { useShowMascot } from "./use-show-mascot";

export default function StatusMascot({ fallback }: { fallback: ReactNode }) {
  const [show] = useShowMascot();
  return show ? <Mascot state="error" size={140} interactive /> : fallback;
}
