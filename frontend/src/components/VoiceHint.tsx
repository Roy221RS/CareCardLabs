import { Mic } from "lucide-react";

export function VoiceHint({ command }: { command: string }) {
  return (
    <span className="voice-hint">
      <Mic size={12} aria-hidden="true" />
      say “{command}”
    </span>
  );
}
