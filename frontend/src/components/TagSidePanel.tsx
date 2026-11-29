import { AlertTriangle, Pill, RotateCcw } from "lucide-react";

export type TranscriptTag = { kind: string; value?: string; segment_id?: number };

function fromText(text: string): { label: string; value: string }[] {
  const found: { label: string; value: string }[] = [];
  const bp = /blood pressure\s*([0-9]+\/[0-9]+)/i.exec(text);
  if (bp) found.push({ label: "Blood pressure", value: bp[1] });
  const temp = /temperature\s*([0-9]+(?:\.[0-9]+)?)/i.exec(text);
  if (temp) found.push({ label: "Temperature", value: temp[1] });
  for (const word of ["fever", "cough", "pain", "cold", "rash", "vomiting"]) {
    if (new RegExp(`\\b${word}\\b`, "i").test(text)) {
      found.push({ label: "Symptom", value: word });
    }
  }
  return found;
}

export function TagSidePanel({ tags, text }: { tags: TranscriptTag[]; text: string }) {
  const medicines = tags.filter((tag) => tag.kind === "medicine");
  const corrections = tags.filter((tag) => tag.kind === "correction");
  const unclear = tags.filter((tag) => tag.kind === "unclear_audio");
  const parsed = fromText(text);
  const empty = medicines.length + corrections.length + unclear.length + parsed.length === 0;
  return (
    <div className="stack" style={{ gap: 10 }}>
      {empty && <p className="card__body">Values stated in the consultation will appear here.</p>}
      {medicines.map((tag, index) => (
        <span className="chip chip-active" key={`medicine-${index}`}>
          <Pill size={12} aria-hidden="true" /> {tag.value ?? "Medicine"}
        </span>
      ))}
      {parsed.map((tag, index) => (
        <span className="chip" key={`parsed-${index}`}>
          {tag.label}: {tag.value}
        </span>
      ))}
      {corrections.map((tag, index) => (
        <span className="chip chip-review" key={`correction-${index}`}>
          <RotateCcw size={12} aria-hidden="true" /> {tag.value ?? "Correction"}
        </span>
      ))}
      {unclear.map((tag, index) => (
        <span className="chip chip-review" key={`unclear-${index}`}>
          <AlertTriangle size={12} aria-hidden="true" /> Unclear audio
        </span>
      ))}
    </div>
  );
}
