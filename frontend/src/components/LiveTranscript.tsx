import { AlertTriangle, RotateCcw } from "lucide-react";
import type { Segment } from "../lib/api-types";
import { formatTime } from "../lib/status";

export function LiveTranscript({
  segments,
  highlighted,
  onRelabel,
}: {
  segments: Segment[];
  highlighted: number[];
  onRelabel: (segment: Segment) => void;
}) {
  if (segments.length === 0) {
    return <p className="card__body">The transcript will appear here as the consultation is captured.</p>;
  }
  return (
    <div className="transcript">
      {segments.map((segment) => {
        const unclear = segment.flagged && !segment.doctor_fixed;
        const source = highlighted.includes(segment.id);
        return (
          <article
            className={`segment${unclear ? " segment--unclear" : ""}${source ? " segment--source" : ""}`}
            key={segment.id}
            id={`segment-${segment.id}`}
          >
            <div className="segment__head">
              <button
                className="btn btn-quiet"
                style={{ minHeight: 26, padding: "0 4px" }}
                onClick={() => onRelabel(segment)}
                aria-label={`Relabel speaker for segment ${segment.seq}`}
              >
                <RotateCcw size={11} aria-hidden="true" /> {segment.speaker}
              </button>
              <span>{formatTime(new Date(segment.start_ms).toISOString())}</span>
            </div>
            <p>{segment.clean_text}</p>
            {unclear && (
              <p className="row" style={{ gap: 6, marginTop: 6, color: "var(--review)", fontSize: 11 }}>
                <AlertTriangle size={12} aria-hidden="true" /> Unclear audio — excluded until fixed
              </p>
            )}
            {segment.corrections.map((correction, index) => {
              const item = correction as { previous?: unknown; final?: unknown };
              return (
                <p className="field__hint" key={`correction-${index}`}>
                  Corrected: {String(item.previous ?? "?")} → {String(item.final ?? "?")}
                </p>
              );
            })}
          </article>
        );
      })}
    </div>
  );
}
