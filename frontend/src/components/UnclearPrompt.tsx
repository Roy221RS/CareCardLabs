import { AlertTriangle } from "lucide-react";

export function UnclearPrompt({
  message,
  onConfirm,
  onEdit,
  onReRecord,
}: {
  message: string;
  onConfirm: () => void;
  onEdit: () => void;
  onReRecord: () => void;
}) {
  return (
    <section className="card card--cream" aria-label="Medicine name needs confirmation">
      <p className="row" style={{ gap: 8, fontWeight: 700 }}>
        <AlertTriangle size={15} aria-hidden="true" />
        {message}
      </p>
      <div className="btn-row" style={{ marginTop: 12 }}>
        <button className="btn btn-primary" onClick={onConfirm}>Confirm</button>
        <button className="btn btn-secondary" onClick={onEdit}>Edit</button>
        <button className="btn btn-secondary" onClick={onReRecord}>Re-record</button>
      </div>
    </section>
  );
}
