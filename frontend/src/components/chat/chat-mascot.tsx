"use client";

// The small mascot under the messages. It follows the reply: thinking after Send, routing (with
// the tier) while the answer arrives, idle when done, sorry for a moment after a failure.

import Mascot from "@/components/mascot/mascot";
import { useShowMascot } from "@/components/mascot/use-show-mascot";

import { useChat } from "./chat-provider";

export default function ChatMascot() {
  const { mascot, messages } = useChat();
  const [show] = useShowMascot();
  if (!show || !mascot) return null;

  const last = messages[messages.length - 1];
  const waiting = last?.pending ? (last.notice ?? (last.text ? "Writing..." : "Thinking...")) : null;

  return (
    <div className="flex items-center gap-3">
      <Mascot state={mascot.state} tier={mascot.tier} size={40} interactive tipAlign="left" />
      {waiting && <p className="text-sm text-ink-muted">{waiting}</p>}
    </div>
  );
}
