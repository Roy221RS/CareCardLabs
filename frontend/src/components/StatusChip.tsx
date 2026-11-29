import { consultationStatus, flagTone } from "../lib/status";

export function StatusChip({ status, type = "consultation" }: { status: string; type?: "consultation" | "flag" }) {
  const label = type === "flag" ? status : consultationStatus(status).label;
  const tone = type === "flag" ? flagTone(status) : consultationStatus(status).tone;
  return <span className={`chip chip-${tone}`}>{label}</span>;
}
