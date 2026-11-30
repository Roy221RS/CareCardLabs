import { useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { SafetyFlag } from "../lib/api-types";
import { StatusChip } from "./StatusChip";

export function SafetyPanel({
  flags,
  onResolve,
  onJump,
  readOnly,
}: {
  flags: SafetyFlag[];
  onResolve: (flag: SafetyFlag, action: "resolved" | "acknowledged", note: string) => void;
  onJump: (flag: SafetyFlag) => void;
  readOnly: boolean;
}) {
  const [notes, setNotes] = useState<Record<number, string>>({});
  if (flags.length === 0) {
    return (
      <p className="alert alert-info">
        <CheckCircle2 size={14} aria-hidden="true" /> No safety flags recorded.
      </p>
    );
  }
  return (
    <div className="stack" style={{ gap: 10 }}>
      {flags.map((flag) => {
        const isOpen = flag.status === "open";
        return (
          <article className={`flag${isOpen ? "" : " flag--resolved"}`} id={`flag-${flag.id}`} key={flag.id}>
            <div className="row-between">
              <button className="btn btn-quiet" style={{ minHeight: 28, padding: 0 }} onClick={() => onJump(flag)}>
                <AlertTriangle size={13} aria-hidden="true" />
                <strong>{flag.type.replaceAll("_", " ")}</strong>
              </button>
              <StatusChip status={flag.status} type="flag" />
            </div>
            <p className="card__body" style={{ marginTop: 6 }}>{flag.message}</p>
            <p className="flag__meta">
              {flag.severity} · {flag.related_item_id ?? "no linked item"}
            </p>
            {isOpen && !readOnly && (
              <div className="stack" style={{ gap: 6, marginTop: 8 }}>
                <input
                  value={notes[flag.id] ?? ""}
                  onChange={(event) => setNotes({ ...notes, [flag.id]: event.target.value })}
                  placeholder="Resolution note (optional)"
                  aria-label={`Resolution note for ${flag.type}`}
                  style={{ minHeight: 36, padding: "6px 10px", border: "1px solid var(--divider)", borderRadius: 8 }}
                />
                <div className="row" style={{ gap: 6 }}>
                  <button className="btn btn-primary" style={{ minHeight: 36 }} onClick={() => onResolve(flag, "resolved", notes[flag.id] ?? "")}>
                    Resolve
                  </button>
                  <button className="btn btn-secondary" style={{ minHeight: 36 }} onClick={() => onResolve(flag, "acknowledged", notes[flag.id] ?? "")}>
                    Acknowledge
                  </button>
                </div>
              </div>
            )}
          </article>
        );
      })}
    </div>
  );
}
