import { createPortal } from "react-dom";

import type { DemoScript, Patient } from "../lib/api-types";

export function ConsentDialog({
  patient,
  script,
  busy,
  onAccept,
  onCancel,
}: {
  patient: Patient | null;
  script: DemoScript | null;
  busy: boolean;
  onAccept: () => void;
  onCancel: () => void;
}) {
  if (!patient) return null;
  return createPortal(
    <div className="modal-backdrop" role="presentation" onMouseDown={onCancel}>
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="consent-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <p className="eyebrow">Before recording</p>
        <h2 id="consent-title" className="modal__title" style={{ marginTop: 8 }}>
          Consent for {patient.name}
        </h2>
        <p className="lede">
          This is a synthetic consultation. Recording starts only after you confirm consent. No voice command can skip this step.
        </p>
        <div className="stack" style={{ marginTop: 20 }}>
          <div className="alert alert-info">
            {script
              ? `Demo script: ${script.id} · ${script.segment_count} segments`
              : "No demo script loaded. Live recording or the dictation pane will be available."}
          </div>
          <p className="card__body">
            Preferred language: {patient.preferred_language === "hi" ? "Hindi" : patient.preferred_language === "kn" ? "Kannada" : "English"}
          </p>
        </div>
        <div className="btn-row" style={{ marginTop: 24 }}>
          <button className="btn btn-primary" onClick={onAccept} disabled={busy}>
            {busy ? "Starting…" : "I consent to recording"}
          </button>
          <button className="btn btn-secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
        </div>
      </section>
    </div>,
    document.body,
  );
}
