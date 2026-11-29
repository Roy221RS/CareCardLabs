/**
 * Member C — post-consultation voice command parser (plan section 7 / phase 9).
 *
 * Contract for Member A:
 *   const action = parseCommand(text, { recording: isRecording });
 *   if (action) showConfirmationChip(describeAction(action));
 *   // apply only after the doctor accepts the chip
 *
 * This module has no imports and no side effects, so it works with typed dev
 * input, browser Web Speech, or any STT provider. `parseCommand` returns null
 * while `recording` is true: commands are never acted on during a consultation.
 * "approve" maps to `open_approval` only — it can never approve a card itself.
 */

export type Language = "hi" | "kn" | "en";
export type FoodTiming = "after food" | "before food";

export interface VoiceContext {
  /** Set from the consultation recorder. Commands are ignored when true. */
  recording?: boolean;
}

interface ActionBase {
  /** The exact text that was parsed, useful for the confirmation chip. */
  utterance: string;
}

export type VoiceAction =
  | (ActionBase & { type: "start_consultation"; patientName: string })
  | (ActionBase & { type: "generate_notes" })
  | (ActionBase & { type: "generate_card"; language: Language })
  | (ActionBase & { type: "change_timing"; medicine: string; timing: FoodTiming })
  | (ActionBase & { type: "remove_medicine"; medicine: string })
  | (ActionBase & {
      type: "add_medicine";
      medicine: string;
      frequency: string | null;
      duration: string | null;
      source: "doctor_command";
    })
  | (ActionBase & { type: "play_card" })
  | (ActionBase & { type: "open_approval" })
  | (ActionBase & { type: "acknowledge" })
  | (ActionBase & { type: "confirm_value"; value: string })
  | (ActionBase & { type: "confirm_medicine"; medicine: string })
  | (ActionBase & { type: "share_whatsapp" })
  | (ActionBase & { type: "export_pdf" });

/** Canonical patient names from `backend/app/seed.py` (synthetic demo data). */
export const PATIENT_NAMES = [
  "Ramesh Kumar",
  "Ananya Gowda",
  "Lakshmi Devi",
  "Arjun Rao",
] as const;

export const DEMO_PATIENT = PATIENT_NAMES[0];

const PATIENT_ALIASES: Record<string, string> = {
  "ramesh kumar": "Ramesh Kumar",
  ramesh: "Ramesh Kumar",
  "ananya gowda": "Ananya Gowda",
  ananya: "Ananya Gowda",
  "lakshmi devi": "Lakshmi Devi",
  lakshmi: "Lakshmi Devi",
  "arjun rao": "Arjun Rao",
  arjun: "Arjun Rao",
};

const WORD_NUMBERS: Record<string, number> = {
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
};

const normalize = (input: string): string =>
  (input || "").replace(/[\u2018\u2019]/g, "'").replace(/\s+/g, " ").trim();

const lower = (input: string): string => input.toLocaleLowerCase();

function findPatient(text: string): string | null {
  const haystack = lower(text);
  const aliases = Object.keys(PATIENT_ALIASES).sort((a, b) => b.length - a.length);
  for (const alias of aliases) {
    if (haystack.includes(alias)) return PATIENT_ALIASES[alias];
  }
  return null;
}

function detectLanguage(text: string): Language | null {
  if (/\b(kannada|kn)\b/i.test(text) || /ಕನ್ನಡ/.test(text)) return "kn";
  if (/\b(hindi|hi)\b/i.test(text) || /हिन्दी|हिंदी/.test(text)) return "hi";
  if (/\b(english|en)\b/i.test(text) || /अंग्रेजी|ಇಂಗ್ಲೀಷ್/.test(text)) return "en";
  return null;
}

function detectTiming(text: string): FoodTiming | null {
  if (
    /\bafter\s+food\b/i.test(text) ||
    /food\s+ke\s+baad/i.test(text) ||
    /ಊಟದ\s+ನಂತರ/.test(text)
  ) {
    return "after food";
  }
  if (
    /\bbefore\s+food\b/i.test(text) ||
    /\bempty\s+stomach\b/i.test(text) ||
    /food\s+se\s+pehle/i.test(text) ||
    /ಊಟದ\s+ಮೊದಲು/.test(text)
  ) {
    return "before food";
  }
  return null;
}

function cleanMedicine(raw: string): string {
  return raw
    .replace(/^(?:the|medicine|prescribe)\s+/i, "")
    .replace(/\s+(?:medicine|tablet|tablets|hai|bara|ge)$/i, "")
    .replace(/[.!?,]+$/, "")
    .trim();
}

function parseFrequency(text: string): string | null {
  if (/\b(once\s+(?:daily|a\s+day)|ek\s*baar)\b/i.test(text)) return "once daily";
  if (/\b(twice\s+daily|two\s+times(\s+daily)?|do\s*baar)\b/i.test(text)) {
    return "twice daily";
  }
  if (/\b(thrice\s+daily|three\s+times(\s+daily)?|teen\s*baar)\b/i.test(text)) {
    return "thrice daily";
  }
  if (/\b(four\s+times(\s+daily)?|qid|char\s*baar)\b/i.test(text)) {
    return "four times daily";
  }
  const numeric = text.match(/\b(\d+)\s+times(?:\s+daily)?\b/i);
  return numeric ? `${numeric[1]} times daily` : null;
}

function parseDuration(text: string): string | null {
  const match = text.match(
    /\bfor\s+(\d+|one|two|three|four|five|six|seven)\s+(day|days|week|weeks)\b/i
  );
  if (!match) return null;
  const word = lower(match[1]);
  const count = WORD_NUMBERS[word] ?? Number(word);
  if (!Number.isFinite(count)) return null;
  const unit = lower(match[2]);
  return unit.startsWith("week") ? `${count * 7} days` : `${count} days`;
}

type Rule = (text: string, utterance: string) => VoiceAction | null;

const RULES: Rule[] = [
  // "demo mode" / "start consultation for Ramesh" / "Ramesh ke liye consultation shuru karo"
  (text, utterance) => {
    const isStart =
      /\bdemo\s*mode\b/i.test(text) ||
      /\bstart\s+(?:the\s+)?(?:consultation|session)\b/i.test(text) ||
      /\b(?:consultation|session)\s+(?:for|shuru|start)\b/i.test(text) ||
      /ke\s+liye\s+consultation/i.test(text);
    if (!isStart) return null;
    const patientName = findPatient(text) ?? (/\bdemo\s*mode\b/i.test(text) ? DEMO_PATIENT : null);
    return patientName ? { type: "start_consultation", patientName, utterance } : null;
  },

  // "play card" / "card bajao" — before generation so "play card in Kannada"
  // never regenerates the card.
  (text, utterance) => {
    const asksToPlay =
      /\bplay\b.*\bcard\b/i.test(text) ||
      /\bcard\s+(?:bajao|play)\b/i.test(text) ||
      /ಕಾರ್ಡ್\s+ನುಡಿಸಿ/.test(text);
    return asksToPlay ? { type: "play_card", utterance } : null;
  },

  // "generate card in Kannada" / "Kannada mein card banao" / "हिंदी में कार्ड बनाओ"
  (text, utterance) => {
    const mentionsCard = /\bcard\b/i.test(text) || /कार्ड|ಕಾರ್ಡ್/.test(text);
    if (!mentionsCard) return null;
    const language = detectLanguage(text);
    return language ? { type: "generate_card", language, utterance } : null;
  },

  // "generate notes" / "notes banao"
  (text, utterance) => {
    const mentionsNotes = /\bnotes?\b/i.test(text) || /नोट्स/.test(text);
    const asksToMake =
      /\b(generate|make|create|banao|banayein|do)\b/i.test(text) ||
      /बनाओ|बनाइए/.test(text);
    return mentionsNotes && asksToMake ? { type: "generate_notes", utterance } : null;
  },

  // "change Dolo to after food" / "Dolo ko food ke baad karein"
  (text, utterance) => {
    const timing = detectTiming(text);
    if (!timing) return null;
    const asksToChange =
      /\b(change|set|update|make|timing)\b/i.test(text) ||
      /\bko\b/.test(text) ||
      /करो|ಮಾಡಿ/.test(text);
    if (!asksToChange) return null;
    const patterns = [
      /^(?:please\s+)?(?:change|set|update|make)?\s*(?:the\s+)?([\w-]+(?:\s+\d+)?)\s+(?:to|timing\s+to|ka\s+timing|ki\s+timing|timing)\s+(?:after|before|empty|food)/i,
      /^(?:please\s+)?(?:change|set|update)?\s*(?:the\s+)?([\w-]+(?:\s+\d+)?)\s+ko\s+(?:food|khana)/i,
    ];
    for (const pattern of patterns) {
      const match = text.match(pattern);
      const medicine = match ? cleanMedicine(match[1]) : "";
      if (medicine) return { type: "change_timing", medicine, timing, utterance };
    }
    return null;
  },

  // "remove Augmentin" / "Augmentin hata do" / "Augmentin tegesi"
  (text, utterance) => {
    const patterns = [
      /^(?:please\s+)?(?:remove|delete|drop|hata\s*do|hatao|hatiye|tegesi|tegyiri)\s+(?:the\s+)?(.+)$/i,
      /^(?:the\s+)?(.+?)\s+(?:hata\s*do|hatao|hatiye|tegesi|tegyiri)$/i,
    ];
    for (const pattern of patterns) {
      const match = text.match(pattern);
      const medicine = match ? cleanMedicine(match[1]) : "";
      if (medicine) return { type: "remove_medicine", medicine, utterance };
    }
    return null;
  },

  // "add Azithral 500 once daily for three days"
  (text, utterance) => {
    const match = text.match(
      /^(?:please\s+)?(?:add|prescribe|start|जोड़ें|ಸೇರಿಸಿ)\s+(?:medicine\s+)?(.+)$/i
    );
    if (!match) return null;
    const namePart = match[1]
      .split(/\s+(?:once|twice|thrice|two|three|four|\d+\s+times|for|के|ಬಾರಿ)\b/i)[0]
      .trim();
    const medicine = cleanMedicine(namePart);
    if (!medicine) return null;
    return {
      type: "add_medicine",
      medicine,
      frequency: parseFrequency(text),
      duration: parseDuration(text),
      source: "doctor_command",
      utterance,
    };
  },

  // "approve" — opens the confirmation UI. Never approves directly.
  (text, utterance) => {
    const asksToApprove =
      /^(?:please\s+)?approve(?:\s+(?:karein|kar\s*do|karun|it))?[.!]?$/i.test(text) ||
      /^(?:please\s+)?स्वीकृत\s+करें[.!]?$/.test(text) ||
      /^(?:please\s+)?ಅನುಮೋದಿಸಿ[.!]?$/.test(text);
    return asksToApprove ? { type: "open_approval", utterance } : null;
  },

  // "it was Dolo 650" / "medicine was Dolo 650"
  (text, utterance) => {
    const match = text.match(/^(?:it|medicine|the\s+medicine)\s+was\s+(.+)$/i);
    const medicine = match ? cleanMedicine(match[1]) : "";
    return medicine ? { type: "confirm_medicine", medicine, utterance } : null;
  },

  // "confirm thrice daily"
  (text, utterance) => {
    const match = text.match(/^(?:please\s+)?confirm\s+(.+)$/i);
    const value = match ? cleanMedicine(match[1]) : "";
    return value ? { type: "confirm_value", value, utterance } : null;
  },

  // "next issue" / "acknowledge" / "confirm" / "agla issue"
  (text, utterance) => {
    const acknowledges =
      /^(?:next(?:\s+issue)?|acknowledge|ack|confirm|next\s+one|agla\s+issue|samajh\s+gaya|ಮುಂದಿನ\s+ಸಮಸ್ಯೆ)[.!]?$/i.test(
        text
      );
    return acknowledges ? { type: "acknowledge", utterance } : null;
  },

  (text, utterance) =>
    /\bwhatsapp\b/i.test(text) && /\b(send|share|bhejo|bhej|karo)\b/i.test(text)
      ? { type: "share_whatsapp", utterance }
      : null,

  (text, utterance) =>
    (/\b(?:export|download|save)\b.*\bpdf\b/i.test(text) ||
      /\bpdf\b.*\b(?:nikaalo|download|save)\b/i.test(text))
      ? { type: "export_pdf", utterance }
      : null,
];

/**
 * Parse a spoken or typed command. Returns null for empty/unknown text and for
 * every command spoken while `recording` is true.
 */
export function parseCommand(
  input: string,
  context: VoiceContext = {}
): VoiceAction | null {
  if (context.recording) return null;
  const utterance = normalize(input);
  if (!utterance) return null;
  for (const rule of RULES) {
    const action = rule(utterance, utterance);
    if (action) return action;
  }
  return null;
}

/** Short confirmation-chip text for Member A's UI. */
export function describeAction(action: VoiceAction): string {
  switch (action.type) {
    case "start_consultation":
      return `Start consultation for ${action.patientName}? (consent still required)`;
    case "generate_notes":
      return "Generate SOAP notes?";
    case "generate_card":
      return `Generate care card in ${action.language.toUpperCase()}?`;
    case "change_timing":
      return `Change ${action.medicine} timing → ${action.timing}?`;
    case "remove_medicine":
      return `Remove ${action.medicine}? (audited)`;
    case "add_medicine": {
      const parts = [
        `Add ${action.medicine}`,
        action.frequency,
        action.duration,
      ].filter(Boolean);
      return `${parts.join(" ")}? (doctor added)`;
    }
    case "play_card":
      return "Play the care card aloud?";
    case "open_approval":
      return "Open the approval confirmation?";
    case "acknowledge":
      return "Acknowledge this issue and continue?";
    case "confirm_value":
      return `Confirm the value “${action.value}”?`;
    case "confirm_medicine":
      return `Confirm the medicine was ${action.medicine}?`;
    case "share_whatsapp":
      return "Send the approved card on WhatsApp?";
    case "export_pdf":
      return "Export the approved card as PDF?";
  }
}

/** Canonical spoken hints to print under Member A's main buttons. */
export const VOICE_HINTS: Record<VoiceAction["type"], string> = {
  start_consultation: "🎙 'start consultation for Ramesh' or 'demo mode'",
  generate_notes: "🎙 'generate notes'",
  generate_card: "🎙 'generate card in Kannada'",
  change_timing: "🎙 'change Dolo to after food'",
  remove_medicine: "🎙 'remove Augmentin'",
  add_medicine: "🎙 'add Azithral 500 once daily for three days'",
  play_card: "🎙 'play card'",
  open_approval: "🎙 'approve'",
  acknowledge: "🎙 'next issue' or 'acknowledge'",
  confirm_value: "🎙 'confirm thrice daily'",
  confirm_medicine: "🎙 'it was Dolo 650'",
  share_whatsapp: "🎙 'send on WhatsApp'",
  export_pdf: "🎙 'export PDF'",
};
