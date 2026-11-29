import type { CareCard } from "./api-types";

export function speechLanguage(language: string): string {
  if (language === "hi") return "hi-IN";
  if (language === "kn") return "kn-IN";
  return "en-IN";
}

function timingLabel(cardMedicine: { morning: boolean; afternoon: boolean; night: boolean }): string {
  const parts = [
    cardMedicine.morning ? "morning" : "",
    cardMedicine.afternoon ? "afternoon" : "",
    cardMedicine.night ? "night" : "",
  ].filter(Boolean);
  return parts.join(", ");
}

export function careCardSpeechText(card: CareCard): string {
  const medicineLines = card.medicine_schedule.map((item) => {
    const timing = timingLabel(item);
    const food = item.food ? `, ${item.food}` : "";
    const days = item.days ? `, for ${item.days} days` : "";
    const instruction = item.instruction_local ? `. ${item.instruction_local}` : "";
    return `${item.name_local} ${timing}${food}${days}${instruction}`;
  });
  const redFlags = card.red_flags.map((item) => `Warning: ${item}`);
  return [card.greeting, ...medicineLines, ...card.diet, card.rest, card.hydration, ...redFlags, card.follow_up]
    .filter((line): line is string => Boolean(line && line.trim()))
    .join(". ");
}
