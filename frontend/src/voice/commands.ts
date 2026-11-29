/**
 * Post-consultation voice command parser.
 *
 * This file implements the agreed Member C interface so Member A can integrate
 * commands before the shared parser lands. Replace the body with the shared
 * parser without changing the exported types.
 */
export type VoiceCommand =
  | { kind: "start_consultation"; patientName?: string }
  | { kind: "demo_mode" }
  | { kind: "generate_notes" }
  | { kind: "generate_card"; language: "hi" | "kn" | "en" }
  | { kind: "change_timing"; medicine: string; timing: string }
  | { kind: "remove_medicine"; medicine: string }
  | {
      kind: "add_medicine";
      medicine: { brand: string; frequency: string; duration: string; timing: string };
    }
  | { kind: "play_card" }
  | { kind: "approve" }
  | { kind: "next_issue" }
  | { kind: "acknowledge" }
  | { kind: "confirm"; value?: string }
  | { kind: "send_whatsapp" }
  | { kind: "export_pdf" };

const LANGUAGES: Record<string, "hi" | "kn" | "en"> = {
  hindi: "hi",
  hi: "hi",
  "हिंदी": "hi",
  kannada: "kn",
  kn: "kn",
  "ಕನ್ನಡ": "kn",
  english: "en",
  en: "en",
};

function pickLanguage(text: string): "hi" | "kn" | "en" | null {
  for (const [word, code] of Object.entries(LANGUAGES)) {
    if (text.includes(word)) return code;
  }
  return null;
}

function quotedOrAfter(pattern: RegExp, text: string): string | null {
  const match = pattern.exec(text);
  return match?.[1]?.trim() || null;
}

function writtenDays(text: string): string {
  const numeric = /\b(\d+)\s*days?\b/.exec(text)?.[1];
  if (numeric) return `${numeric} days`;
  const words: Record<string, string> = {
    one: "1 day", two: "2 days", three: "3 days", four: "4 days", five: "5 days",
    seven: "7 days", ten: "10 days", teen: "14 days",
  };
  for (const [word, value] of Object.entries(words)) {
    if (new RegExp(`\\b${word}\\s+days?\\b`).test(text)) return value;
  }
  return "3 days";
}

export function parseVoiceCommand(raw: string): VoiceCommand | null {
  const original = raw.trim();
  const text = original.toLowerCase();
  if (!text) return null;

  if (/\bdemo mode\b|\bdemo\b/.test(text)) return { kind: "demo_mode" };

  const start = quotedOrAfter(/(?:start consultation|start).*?\bfor\s+(.+)/i, original);
  if (start || /\bstart consultation\b/.test(text)) {
    return { kind: "start_consultation", patientName: start ?? undefined };
  }

  if (/\bgenerate notes\b|notes banao/.test(text)) return { kind: "generate_notes" };

  if (/\b(card|care card)\b/.test(text) && /\b(generate|banao|make)\b/.test(text)) {
    const language = pickLanguage(text);
    if (language) return { kind: "generate_card", language };
  }

  if (/\bplay card\b|\bplay audio\b/.test(text)) return { kind: "play_card" };
  if (/\bapprove\b/.test(text)) return { kind: "approve" };
  if (/\bnext issue\b|\bnext flag\b/.test(text)) return { kind: "next_issue" };
  if (/\backnowledge\b/.test(text)) return { kind: "acknowledge" };
  if (/\bsend on whatsapp\b|\bwhatsapp\b/.test(text)) return { kind: "send_whatsapp" };
  if (/\bexport pdf\b|\bprint\b/.test(text)) return { kind: "export_pdf" };

  if (/\bremove\b|\bdelete\b|hatao/.test(text)) {
    const medicine = quotedOrAfter(/(?:remove|delete|hatao)\s+(.+)/i, original);
    if (medicine) return { kind: "remove_medicine", medicine };
  }

  if (/\bchange\b|\bset\b|badlo/.test(text) && /\bfood\b/.test(text)) {
    const medicine = quotedOrAfter(/(?:change|set)\s+(.+?)\s+(?:to|timing)/i, original);
    const timing = /before food|empty stomach|khali pet/.test(text)
      ? "before food"
      : /night|raat|shaam/.test(text)
        ? "at night"
        : "after food";
    if (medicine) return { kind: "change_timing", medicine, timing };
  }

  if (/\badd\b|jodo/.test(text)) {
    const match = /(?:add|jodo)\s+([a-z0-9-]+(?:\s+[a-z0-9-]+)?(?:\s+\d+)?)(?:\s+once daily|\s+twice daily|\s+thrice daily|,|$)/i.exec(original);
    if (match) {
      return {
        kind: "add_medicine",
        medicine: {
          brand: titleCase(match[1].trim()),
          frequency: /thrice daily/.test(text) ? "thrice daily" : /twice daily/.test(text) ? "twice daily" : "once daily",
          duration: writtenDays(text),
          timing: /before food|khali pet/.test(text) ? "before food" : "after food",
        },
      };
    }
  }

  if (/^it was (.+)$/i.test(original)) {
    return { kind: "confirm", value: quotedOrAfter(/^it was (.+)$/i, original) ?? undefined };
  }

  if (/\bconfirm\b|\bconfirm karo\b/.test(text)) {
    const value = quotedOrAfter(/confirm\s+(.+(?:daily|food|tablet|syrup|dose|650)\b.*)/i, original);
    return { kind: "confirm", value: value ?? undefined };
  }

  return null;
}

function titleCase(value: string): string {
  return value.replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function describeCommand(command: VoiceCommand): string {
  switch (command.kind) {
    case "start_consultation":
      return command.patientName
        ? `Start consultation for ${command.patientName}?`
        : "Start consultation?";
    case "demo_mode":
      return "Turn on demo mode?";
    case "generate_notes":
      return "Generate notes?";
    case "generate_card":
      return `Generate care card in ${languageLabel(command.language)}?`;
    case "change_timing":
      return `Change ${command.medicine} timing to ${command.timing}?`;
    case "remove_medicine":
      return `Remove ${command.medicine}?`;
    case "add_medicine":
      return `Add ${command.medicine.brand} ${command.medicine.frequency}, ${command.medicine.timing}?`;
    case "play_card":
      return "Play care card audio?";
    case "approve":
      return "Review and approve this note?";
    case "next_issue":
      return "Go to the next safety issue?";
    case "acknowledge":
      return "Acknowledge this safety issue?";
    case "confirm":
      return command.value ? `Confirm ${command.value}?` : "Confirm the selected value?";
    case "send_whatsapp":
      return "Open WhatsApp share dialog?";
    case "export_pdf":
      return "Open print view?";
  }
}

function languageLabel(code: "hi" | "kn" | "en"): string {
  return code === "hi" ? "Hindi" : code === "kn" ? "Kannada" : "English";
}
