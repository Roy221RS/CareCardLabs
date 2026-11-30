export type StatusTone = "neutral" | "active" | "review" | "approved" | "danger";

export function consultationStatus(status: string): { label: string; tone: StatusTone } {
  switch (status) {
    case "consent_pending":
      return { label: "Consent pending", tone: "review" };
    case "recording":
      return { label: "Listening", tone: "active" };
    case "ended":
      return { label: "Notes to generate", tone: "review" };
    case "generated":
      return { label: "Awaiting review", tone: "review" };
    case "approved":
      return { label: "Approved", tone: "approved" };
    default:
      return { label: status.replaceAll("_", " "), tone: "neutral" };
  }
}

export function flagTone(status: string): StatusTone {
  if (status === "resolved" || status === "acknowledged") return "approved";
  if (status === "open") return "review";
  return "neutral";
}

export function formatTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  }).format(new Date(value));
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  }).format(new Date(value));
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function languageLabel(code: string | null | undefined): string {
  switch (code) {
    case "hi":
      return "Hindi";
    case "kn":
      return "Kannada";
    case "en":
      return "English";
    case "mixed":
      return "Mixed";
    default:
      return "Not set";
  }
}
